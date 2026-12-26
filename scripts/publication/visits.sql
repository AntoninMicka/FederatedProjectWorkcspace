-- SPDX-FileCopyrightText: 2026 Antonín Mička
-- SPDX-License-Identifier: MPL-2.0
CREATE TABLE IF NOT EXISTS fpw_publication_visits (
    scope TEXT NOT NULL,
    hostname TEXT NOT NULL,
    day TEXT NOT NULL,
    path TEXT NOT NULL,
    visits INTEGER NOT NULL DEFAULT 0 CHECK(visits >= 0),
    pageviews INTEGER NOT NULL DEFAULT 0 CHECK(pageviews >= 0),
    PRIMARY KEY (scope, hostname, day, path)
) WITHOUT ROWID;
