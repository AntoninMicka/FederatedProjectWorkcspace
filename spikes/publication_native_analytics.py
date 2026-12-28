# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Read-only Cloudflare Web Analytics, bounded by the assigned project domains."""
from datetime import date, datetime, timedelta, timezone
import math
from urllib.parse import urlsplit

from spikes.metadata import require
from spikes.publication_cloudflare import CloudflareUnavailable
from spikes.publication_release import digest, encoded

DATASET = 'rumPageloadEventsAdaptiveGroups'
SETTINGS = '''query WorkspaceAnalyticsLimits($account: String!) {
  viewer { accounts(filter: {accountTag: $account}) {
    settings { rumPageloadEventsAdaptiveGroups {
      enabled maxDuration maxPageSize notOlderThan
    } }
  } }
}'''
# Totals are an independent aggregate: bounded top lists are not summed into it.
GROUPS = {
    'total': (),
    'daily': ('date',),
    'domains': ('requestHost',),
    'pages': ('requestHost', 'requestPath'),
    'countries': ('countryName',),
    'devices': ('deviceType',),
    'referrers': ('refererHost',),
}
GROUP_LIMIT = 200


class NativeAnalyticsUnavailable(CloudflareUnavailable):
    def __init__(self, diagnostic, message):
        self.diagnostic, self.message = diagnostic, message
        super().__init__('Native analytics unavailable')


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 10**18:
        raise CloudflareUnavailable('Invalid native analytics metric')
    return value


def _text(value, maximum=512):
    if not isinstance(value, str) or len(value) > maximum or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise CloudflareUnavailable('Invalid native analytics dimension')
    return value


class CloudflareWebAnalytics:
    def __init__(self, service):
        from spikes.publication_analytics import PublicationAnalytics
        self.service = service
        self.legacy = PublicationAnalytics(service)
        self.deployment = service.cms.deployment

    def _query(self, binding, query, variables):
        variables = dict(variables, account=binding['account_id'])
        data = self.deployment.transport._request('POST', '/graphql',
            self.deployment._credential(binding), value=dict(query=query, variables=variables), graphql=True)
        try:
            accounts = data['viewer']['accounts']
            if not isinstance(accounts, list) or len(accounts) != 1 or not isinstance(accounts[0], dict):
                raise ValueError()
            return accounts[0]
        except (KeyError, TypeError, ValueError):
            raise CloudflareUnavailable('Native analytics account is unavailable') from None

    def report(self, request):
        require(set(request) == {'project_id','site_set_id','start','end','hostname','source'}
                and request['source'] == 'cloudflare', 'Invalid native analytics scope')
        pid, sid = request['project_id'], request['site_set_id']
        hosts = self.legacy._scope(pid, sid)  # Authorization and privacy before provider access.
        try:
            start, end = date.fromisoformat(request['start']), date.fromisoformat(request['end'])
        except (ValueError, TypeError):
            raise ValueError('Invalid analytics date interval') from None
        now = datetime.now(timezone.utc)
        require(start.isoformat() == request['start'] and end.isoformat() == request['end']
                and start <= end <= now.date() and (end-start).days <= 365,
                'Choose an interval of at most 366 days through today')
        host = request['hostname']
        require(host is None or isinstance(host, str) and host in hosts, 'Analytics domain is outside this project')
        result = dict(state='unavailable', source='cloudflare', dataset=DATASET,
            start=request['start'], end=request['end'], timezone='UTC', daily=[], domains=[], pages=[],
            countries=[], devices=[], referrers=[], totals=None, observed_at=None, truncated_groups=[],
            sampled=True, activation='managed-by-cloudflare')
        try:
            target = self.service._target(pid, sid)
        except (ValueError, OSError):
            return dict(result, diagnostic='target-unassigned', message='Tento uzel nemá ověřený publikační cíl tohoto projektu. Zkontrolujte přiřazení v nastavení publikování.')
        selected = sorted(({host} if host else set(hosts)) & set(target['allowed_hostnames']))
        if not selected:
            return dict(result, diagnostic='hostname-unassigned', message='Vybrané weby nejsou přiřazené publikačnímu cíli. Nativní statistiky nebyly načtené.')
        try:
            binding = self.deployment._binding()
            if target['binding_sha256'] != digest(encoded(binding)):
                raise NativeAnalyticsUnavailable('scope-changed', 'Připojení projektu se změnilo. Ověřte publikační cíl a načtěte statistiky znovu.')
            settings = self._query(binding, SETTINGS, {})
            limits = settings.get('settings', {}).get(DATASET)
            if not isinstance(limits, dict) or limits.get('enabled') is not True:
                raise NativeAnalyticsUnavailable('dataset-unavailable', 'Cloudflare tento dataset nepovolil. Ověřte Account Analytics Read a dostupnost Web Analytics pro účet.')
            for field in ('maxDuration', 'maxPageSize', 'notOlderThan'):
                if type(limits.get(field)) is not int or limits[field] <= 0:
                    raise CloudflareUnavailable('Invalid native analytics limits')
            since = datetime.combine(start, datetime.min.time(), timezone.utc)
            until = min(datetime.combine(end+timedelta(days=1), datetime.min.time(), timezone.utc), now)
            if since < now-timedelta(seconds=limits['notOlderThan']) or (until-since).total_seconds() > limits['maxDuration']:
                raise NativeAnalyticsUnavailable('interval-unavailable', 'Období překračuje dostupnou historii nebo délku dotazu Cloudflare. Zkraťte je; chybějící historie není nulová návštěvnost.')
            # Keep every requested grouping bounded, with one extra row to detect
            # a truncated top list. Daily/domain groups must always be complete.
            limit = min(GROUP_LIMIT+1, limits['maxPageSize'])
            parts = []
            for name, dimensions in GROUPS.items():
                count = 1 if name == 'total' else min(367 if name == 'daily' else 33 if name == 'domains' else limit, limits['maxPageSize'])
                dimension = 'dimensions {'+' '.join(dimensions)+'}' if dimensions else ''
                order = 'date_ASC' if name == 'daily' else 'count_DESC'
                parts.append(f'{name}: {DATASET}(limit: {count}, filter: $filter, orderBy: [{order}]) {{ count sum {{ visits }} {dimension} }}')
            query = 'query WorkspaceWebAnalytics($account: String!, $filter: AccountRumPageloadEventsAdaptiveGroupsFilter_InputObject!) { viewer { accounts(filter: {accountTag: $account}) {'+' '.join(parts)+'} } }'
            filters = dict(datetime_geq=since.isoformat().replace('+00:00','Z'),
                datetime_lt=until.isoformat().replace('+00:00','Z'), requestHost_in=selected)
            groups = self._query(binding, query, dict(filter=filters))
            parsed, truncated = self._parse(groups, selected, start, end, limit, limits['maxPageSize'])
            # Do not publish a result against a changed local identity or scope.
            if self.deployment._binding() != binding or self.service._target(pid, sid) != target or self.legacy._scope(pid, sid) != hosts:
                raise NativeAnalyticsUnavailable('scope-changed', 'Při načítání se změnilo připojení nebo rozsah projektu. Načtěte statistiky znovu.')
            state = 'current' if parsed['totals']['pageviews'] or parsed['totals']['visits'] else 'empty'
            return dict(result, **parsed, state=state, limits=limits,
                queried_hosts=selected, excluded_hosts=sorted(set(hosts)-set(selected)) if host is None else [],
                truncated_groups=truncated, observed_at=datetime.now(timezone.utc).isoformat(),
                message='Data Cloudflare Web Analytics. Metriky mohou být vzorkované; návštěvy nejsou unikátní lidé.' if state == 'current' else 'Cloudflare za toto období nevrátil návštěvy. Ověřte zapnutí Web Analytics pro web; prázdný přehled nedokládá aktivní sběr.')
        except NativeAnalyticsUnavailable as error:
            return dict(result, diagnostic=error.diagnostic, message=error.message)
        except (CloudflareUnavailable, OSError, ValueError, KeyError, TypeError, OverflowError):
            return dict(result, diagnostic='provider-unavailable', message='Nativní statistiky nelze načíst. Ověřte připojení, Account Analytics Read a dostupnost datasetu a období. Nedostupná data nejsou nula.')

    @staticmethod
    def _parse(groups, hosts, start, end, limit, page_size):
        parsed, truncated = {}, []
        for name, dimensions in GROUPS.items():
            rows = groups.get(name)
            if not isinstance(rows, list):
                raise CloudflareUnavailable('Missing native analytics group')
            bound = 1 if name == 'total' else min(367 if name == 'daily' else 33 if name == 'domains' else limit, page_size)
            if len(rows) > bound or name in ('daily','domains') and len(rows) >= bound:
                raise CloudflareUnavailable('Native analytics grouping exceeds complete report limits')
            if name not in ('total','daily','domains') and len(rows) >= limit:
                truncated.append(name)
            values, seen = [], set()
            for row in rows:
                metrics = dict(visits=_number(row['sum']['visits']), pageviews=_number(row['count']))
                dims = row.get('dimensions', {})
                if not isinstance(dims, dict):
                    raise CloudflareUnavailable('Invalid native analytics dimensions')
                key = tuple(_text(dims.get(d)) for d in dimensions)
                if key in seen:
                    raise CloudflareUnavailable('Duplicate native analytics group')
                seen.add(key)
                if 'requestHost' in dimensions and dims['requestHost'] not in hosts:
                    raise CloudflareUnavailable('Native analytics escaped project scope')
                if name == 'daily':
                    day = date.fromisoformat(dims['date'])
                    if not start <= day <= end or day.isoformat() != dims['date']:
                        raise CloudflareUnavailable('Native analytics escaped date scope')
                    value = dict(day=dims['date'], **metrics)
                elif name in ('domains','pages'):
                    value = dict(hostname=dims['requestHost'], **metrics)
                    if name == 'pages':
                        # No query strings/fragments in Workspace or CSV exports.
                        parts = urlsplit(dims['requestPath'])
                        path = parts.path
                        if parts.scheme or parts.netloc or not path.startswith('/') or path.startswith('//'):
                            raise CloudflareUnavailable('Invalid native analytics page path')
                        value['path'] = path
                elif name == 'total':
                    value = metrics
                else:
                    value = dict(value=key[0], **metrics)
                values.append(value)
            parsed[name] = values[:GROUP_LIMIT] if name not in ('total','daily','domains') else values
        totals = parsed.pop('total')
        if len(totals) > 1:
            raise CloudflareUnavailable('Invalid native analytics total')
        if not totals and any(parsed.values()):
            raise CloudflareUnavailable('Missing native analytics total')
        parsed['totals'] = totals[0] if totals else dict(visits=0, pageviews=0)
        days = {row['day']:row for row in parsed['daily']}
        parsed['daily'] = [days.get((start+timedelta(days=i)).isoformat(), dict(day=(start+timedelta(days=i)).isoformat(), visits=0, pageviews=0)) for i in range((end-start).days+1)]
        domains = {row['hostname']:row for row in parsed['domains']}
        parsed['domains'] = [domains.get(host,dict(hostname=host,visits=0,pageviews=0)) for host in hosts]
        return parsed, truncated
