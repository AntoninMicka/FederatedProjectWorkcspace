# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Project-scoped native/D1 reports and atomic node-local D1 binding."""
import csv
import io
import json
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from spikes.metadata import require, uuid
from spikes.publication_cloudflare import CloudflareUnavailable, PORTAL_ID
from spikes.publication_release import encoded, digest
from spikes.publication_schema import schema


class AnalyticsConnectionError(ValueError):
    """The read-only schema probe could not verify the selected database."""


class PublicationAnalytics:
    def __init__(self, service):
        self.service=service
        self.deployment=service.cms.deployment

    def _scope(self,pid,sid,*,manage=False):
        self.service._authorize(pid,manage=manage)
        if manage:self.service._admin()
        state,site=self.service._site(pid,sid)
        hosts={s['hostname'] for s in site['config']['sites']}
        hosts.update(p['hostname'] for p in state[4].values() if p['schema']==schema('page') and p['site_set_id']==sid and p['disclosure']=='candidate'
                     and self.service._readable(state[3][p['id']]) and state[3][p['id']]['privacy'] in {'public','project'})
        return sorted(hosts)

    def _config(self,pid,sid):
        try:config=self.deployment.analytics_config()
        except FileNotFoundError:return None
        if config and config['project_id']==pid and config['site_set_id']==sid:return config
        return None

    def _query(self,config,sql,params):
        binding=self.deployment._binding()
        require(all(config[k]==binding[k] for k in ('account_id','worker_name')),'Analytics connection changed')
        path='/accounts/'+binding['account_id']+'/d1/database/'+config['database_id']+'/query'
        result=self.deployment.transport._request('POST',path,self.deployment._credential(binding),value=dict(sql=sql,params=params))
        if not isinstance(result,list) or len(result)!=1 or result[0].get('success') is not True or not isinstance(result[0].get('results'),list):
            raise CloudflareUnavailable('Invalid analytics query response')
        return result[0]['results']

    def status(self,request):
        require(set(request)=={'project_id','site_set_id'},'Invalid analytics scope')
        hosts=self._scope(request['project_id'],request['site_set_id'])
        config=self._config(request['project_id'],request['site_set_id'])
        return dict(state='configured' if config and config['hosts'] else 'disable-pending' if config else 'unconfigured',
                    hosts=hosts,enabled_hosts=config['hosts'] if config else [],database_id=config['database_id'] if config else None,
                    revision=digest(encoded(config)),activation='requires-publication',timezone='Europe/Prague',
                    default_source='cloudflare',sources=['cloudflare','d1'])

    def configure(self,request):
        require(set(request)=={'project_id','site_set_id','database_id','hosts','expected_revision','operation_id','confirmed'} and request['confirmed'] is True,'Analytics configuration needs confirmation')
        pid,sid=request['project_id'],request['site_set_id'];uuid(request['operation_id']);uuid(request['database_id'])
        hosts=self._scope(pid,sid,manage=True)
        require(isinstance(request['hosts'],list) and len(request['hosts'])<=32 and all(isinstance(h,str) and h in hosts for h in request['hosts']) and len(set(request['hosts']))==len(request['hosts']),'Invalid analytics host selection')
        self.service._target(pid,sid)
        raw=encoded(request).decode()
        with self.deployment._writer(),self.deployment._database() as db:
            row=db.execute('SELECT request_json,receipt_json FROM analytics_receipts WHERE operation_id=?',(request['operation_id'],)).fetchone()
            if row:
                require(row[0]==raw,'Analytics operation belongs to another request');return json.loads(row[1])
            require(not self.deployment._has_pending(),'Reconcile pending external operations first')
            previous=self.deployment.analytics_config()
            require(previous is None or all(previous[k]==request[k] for k in ('project_id','site_set_id')),'Analytics belongs to another publication target')
            require(digest(encoded(previous))==request['expected_revision'],'Analytics configuration changed; reload')
            binding=self.deployment._binding()
            config=dict(project_id=pid,site_set_id=sid,database_id=request['database_id'],hosts=sorted(request['hosts']),account_id=binding['account_id'],worker_name=binding['worker_name'])
            # Read-only schema probe; never creates or migrates a remote database.
            if config['hosts']:
                try:self._query(config,'SELECT scope,hostname,day,path,visits,pageviews FROM fpw_publication_visits LIMIT 0',[])
                except (CloudflareUnavailable,OSError):raise AnalyticsConnectionError('Analytics schema is unavailable') from None
            result=dict(state='saved',revision=digest(encoded(config)),message='Nastavení uloženo. Zveřejněte je potvrzenou publikací webu; ostatní stránky stejného Workeru se převezmou z vydání.')
            db.execute('INSERT INTO publication_analytics VALUES(?,?) ON CONFLICT(portal_id) DO UPDATE SET value_json=excluded.value_json',(PORTAL_ID,encoded(config).decode()))
            db.execute('INSERT INTO analytics_receipts VALUES(?,?,?)',(request['operation_id'],raw,encoded(result).decode()))
            db.commit();self.service.checkpoint('analytics-config-committed')
            return result

    def report(self,request):
        if request.get('source') == 'cloudflare':
            from spikes.publication_native_analytics import CloudflareWebAnalytics
            return CloudflareWebAnalytics(self.service).report(request)
        if 'source' in request:
            require(request['source']=='d1','Unknown analytics source')
            request={k:v for k,v in request.items() if k!='source'}
        require(set(request)=={'project_id','site_set_id','start','end','hostname'},'Invalid analytics report scope')
        pid,sid=request['project_id'],request['site_set_id'];hosts=self._scope(pid,sid)
        try:start=date.fromisoformat(request['start']);end=date.fromisoformat(request['end'])
        except (ValueError,TypeError):raise ValueError('Invalid analytics date interval') from None
        today=datetime.now(ZoneInfo('Europe/Prague')).date()
        require(start.isoformat()==request['start'] and end.isoformat()==request['end'] and start<=end<=today and (end-start).days<=365,'Choose an interval of at most 366 days through today')
        host=request['hostname'];require(host is None or isinstance(host,str) and host in hosts,'Analytics domain is outside this project')
        config=self._config(pid,sid)
        result=dict(state='unconfigured',start=request['start'],end=request['end'],timezone='Europe/Prague',daily=[],domains=[],pages=[],totals=None,observed_at=None)
        if not config:return result
        selected=sorted({host} if host else set(hosts))
        if not selected:return dict(result,state='disabled')
        where='scope=? AND hostname IN ('+','.join('?' for _ in selected)+') AND day>=? AND day<=?'
        try:
            rows=self._query(config,'SELECT hostname,day,path,visits,pageviews FROM fpw_publication_visits WHERE '+where+' ORDER BY day,hostname,path LIMIT 20001',[pid+':'+sid,*selected,request['start'],request['end']])
            require(len(rows)<=20000,'Analytics interval contains too many rows; narrow it')
            daily={};domains={};pages={}
            for row in rows:
                require(row['hostname'] in selected and isinstance(row['path'],str) and len(row['path'])<=512 and (row['path']=='' or re.fullmatch(r'/[A-Za-z0-9/_.~-]*',row['path'])) and start.isoformat()<=row['day']<=end.isoformat() and all(type(row[k]) is int and row[k]>=0 for k in ('visits','pageviews')),'Invalid analytics aggregate')
                for key,group in ((row['day'],daily),(row['hostname'],domains),((row['hostname'],row['path']),pages)):
                    total=group.setdefault(key,dict(visits=0,pageviews=0));total['visits']+=row['visits'];total['pageviews']+=row['pageviews']
            totals=dict(visits=sum(v['visits'] for v in domains.values()),pageviews=sum(v['pageviews'] for v in domains.values()))
            series=[dict(day=(start+timedelta(days=i)).isoformat(),**daily.get((start+timedelta(days=i)).isoformat(),dict(visits=0,pageviews=0))) for i in range((end-start).days+1)]
            return dict(result,state='current' if rows else 'empty',totals=totals,daily=series,domains=[dict(hostname=h,**domains.get(h,dict(visits=0,pageviews=0))) for h in selected],pages=[dict(hostname=h,path=p,**v) for (h,p),v in sorted(pages.items()) if p],observed_at=datetime.now(timezone.utc).isoformat())
        except (CloudflareUnavailable,OSError):
            return dict(result,state='unavailable',message='Statistiky nelze načíst. Ověřte připojení, schéma a oprávnění D1 Read; nedostupná data nejsou nula.')

    def export(self,request):
        report=self.report(request)
        require(report['state'] in {'current','empty'},'Analytics export is unavailable')
        if report.get('source')=='cloudflare':
            out=io.StringIO();writer=csv.writer(out)
            writer.writerow(['source','timezone','dimension','day','hostname','path','value','visits','pageviews','truncated','sampled','observed_at'])
            def cell(value):
                return "'"+value if isinstance(value,str) and value.startswith(('=','+','-','@')) else value
            for dimension in ('total','daily','domains','pages','countries','devices','referrers'):
                rows=[report['totals']] if dimension=='total' else report[dimension]
                for row in rows:
                    writer.writerow([cell(v) for v in ['cloudflare',report['timezone'],dimension,row.get('day',''),row.get('hostname',''),row.get('path',''),row.get('value',''),row['visits'],row['pageviews'],dimension in report['truncated_groups'],True,report['observed_at']]])
            return dict(filename='cloudflare-navstevnost-'+report['start']+'-'+report['end']+'.csv',csv=out.getvalue(),report=report)
        out=io.StringIO();writer=csv.writer(out);writer.writerow(['dimension','day','hostname','path','visits','pageviews'])
        for dimension in ('daily','domains','pages'):
            for row in report[dimension]:writer.writerow([dimension,row.get('day',''),row.get('hostname',''),row.get('path',''),row['visits'],row['pageviews']])
        return dict(filename='navstevnost-'+report['start']+'-'+report['end']+'.csv',csv=out.getvalue(),report=report)
