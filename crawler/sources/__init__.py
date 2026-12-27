from crawler.sources.topdev import TopDev
from crawler.sources.vietnamworks import VietnamWorks

SOURCES = {cls.name: cls for cls in (TopDev, VietnamWorks)}
RETIRED_SOURCES = {"topdev"}  # names of sources we no longer crawl (JC-004); history and reparse still work
ACTIVE = [n for n in SOURCES if n not in RETIRED_SOURCES]