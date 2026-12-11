"""Local CSV referral filtering. No model, ranking, or external search here."""
from pathlib import Path
import pandas as pd
from urllib.parse import urlsplit

DATA_PATH = Path(__file__).resolve().parents[1] / 'data' / 'solicitors.csv'
REQUIRED = ['id','sra_number','practice_name','authorisation_type','authorisation_status','organisation_type','work_areas','town','postcode','county','country','phone','email','website']
CATEGORY_AREAS = {
    'Employment': ('Employment',),
    'Housing': ('Landlord and Tenant (Commercial and Domestic)',),
    'Family': ('Family / Matrimonial','Children'),
    'Immigration': ('Immigration',),
    'Criminal': ('Criminal',),
    'Consumer': ('Consumer',),
    'Personal Injury': ('Personal Injury',),
    'Wills and Probate': ('Wills, Trusts and Tax Planning','Probate and Estate Administration'),
    'Business and Commercial': ('Commercial / Corporate Work for Non-Listed Companies and Other','Commercial / Corporate Work for Listed Companies'),
    'General Civil Dispute': ('Litigation - Other',),
}


def load_directory(path=DATA_PATH):
    raw = pd.read_csv(path, dtype=str, keep_default_na=False, encoding='utf-8-sig')
    missing = set(REQUIRED) - set(raw.columns)
    if missing:
        raise ValueError('Missing directory columns: ' + ', '.join(sorted(missing)))
    data = raw[REQUIRED].copy()
    for col in REQUIRED:
        data[col] = data[col].str.strip()
    # Conservative inclusion, based on values in the supplied snapshot, not live SRA verification.
    eligible = (data.country.str.casefold().isin(['england','wales']) &
                data.authorisation_status.str.upper().eq('YES') &
                data.organisation_type.str.upper().eq('FIRMSRA') &
                data.authorisation_type.str.upper().isin(['RECBODY','RECSOLE','LICBODY']) &
                data.sra_number.ne('') & data.practice_name.ne(''))
    firms = data.loc[eligible].copy()
    stats = {'total':len(raw), 'eligible':len(firms), 'with_work_areas':int(firms.work_areas.ne('').sum())}
    return firms, stats


def _areas(value):
    # A single source label contains an embedded comma; protect it before splitting.
    return frozenset(part.strip().replace('Wills; Trusts and Tax Planning','Wills, Trusts and Tax Planning').casefold()
                     for part in value.replace('Wills, Trusts and Tax Planning','Wills; Trusts and Tax Planning').split(',') if part.strip())


def matching_firms(firms, category, town='', postcode='', country=''):
    areas = CATEGORY_AREAS.get(category)
    if not areas:
        return firms.iloc[:0].copy()
    target = set(a.casefold() for a in areas)
    mask = firms.work_areas.map(lambda s: bool(_areas(s) & target))
    if town.strip():
        mask &= firms.town.str.casefold().eq(town.strip().casefold())
    if country.strip():
        mask &= firms.country.str.casefold().eq(country.strip().casefold())
    if postcode.strip():
        query = ' '.join(postcode.upper().split())
        # Match a full postcode or outward code exactly, never an arbitrary prefix.
        full = firms.postcode.str.upper().str.replace(r'\s+', '', regex=True)
        outward = full.str[:-3]
        q = query.replace(' ','')
        mask &= full.eq(q) | outward.eq(q)
    return firms.loc[mask].sort_values(['practice_name','town','sra_number'], key=lambda s:s.str.casefold(), kind='stable').reset_index(drop=True)


def safe_website(value):
    value = value.strip()
    if not value:
        return None
    if '://' not in value:
        if ':' in value or value.startswith(('/', '\\')):
            return None
        value = 'https://' + value
    try:
        parsed = urlsplit(value)
        _ = parsed.port  # reject malformed ports
        if parsed.scheme.lower() in ('http','https') and parsed.hostname and not parsed.username and not parsed.password and not any(c.isspace() for c in value):
            return value
    except ValueError:
        pass
    return None
