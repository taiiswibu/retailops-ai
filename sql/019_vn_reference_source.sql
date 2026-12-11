-- Retailer facts are staged with attribution; no retailer HTML/images are stored.
INSERT INTO open_catalog.data_sources(id,name,url,license)
VALUES ('genshai','Genshai public price facts','https://genshai.com.vn',
        'Public pages; fact-only reference with URL attribution')
ON CONFLICT (id) DO NOTHING;
ALTER TABLE open_catalog.crawl_runs DROP CONSTRAINT IF EXISTS crawl_runs_source_selection_check;
ALTER TABLE open_catalog.crawl_runs ADD CONSTRAINT crawl_runs_source_selection_check
    CHECK (source_selection IN ('both','off','prices','vn'));
