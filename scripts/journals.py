JOURNALS = [
    # Political science top 3
    {"key": "apsr", "group": "political_science", "name": "American Political Science Review", "abbrev": "APSR", "issn": "0003-0554", "start_year": 1906},
    {"key": "ajps", "group": "political_science", "name": "American Journal of Political Science", "abbrev": "AJPS", "issn": "0092-5853", "start_year": 1973,
     "extra_issns": [{"issn": "0026-3397", "from_year": 1957, "to_year": 1965}]},
    {"key": "jop", "group": "political_science", "name": "The Journal of Politics", "abbrev": "JOP", "issn": "0022-3816", "start_year": 1939},
    # Economics top 5
    {"key": "aer", "group": "economics", "name": "American Economic Review", "abbrev": "AER", "issn": "0002-8282", "start_year": 1999},
    {"key": "econometrica", "group": "economics", "name": "Econometrica", "abbrev": "ECMA", "issn": "0012-9682", "start_year": 1933},
    {"key": "jpe", "group": "economics", "name": "Journal of Political Economy", "abbrev": "JPE", "issn": "0022-3808", "start_year": 1892},
    {"key": "qje", "group": "economics", "name": "The Quarterly Journal of Economics", "abbrev": "QJE", "issn": "0033-5533", "start_year": 1886},
    {"key": "restud", "group": "economics", "name": "The Review of Economic Studies", "abbrev": "ReStud", "issn": "0034-6527", "start_year": 1933},
    # AEA sub-journals
    {"key": "aej-applied", "group": "economics", "name": "American Economic Journal: Applied Economics", "abbrev": "AEJ:Applied", "issn": "1945-7782", "start_year": 2009},
    {"key": "aej-macro", "group": "economics", "name": "American Economic Journal: Macroeconomics", "abbrev": "AEJ:Macro", "issn": "1945-7707", "start_year": 2009},
    {"key": "aej-micro", "group": "economics", "name": "American Economic Journal: Microeconomics", "abbrev": "AEJ:Micro", "issn": "1945-7669", "start_year": 2009},
    {"key": "aej-policy", "group": "economics", "name": "American Economic Journal: Economic Policy", "abbrev": "AEJ:Policy", "issn": "1945-7731", "start_year": 2009},
    {"key": "aer-insights", "group": "economics", "name": "American Economic Review: Insights", "abbrev": "AER:Insights", "issn": "2640-205X", "start_year": 2019},
]

BY_KEY = {j["key"]: j for j in JOURNALS}
