"""Consent-based postcode district proximity; no precise coordinates retained."""
import re
import math
import requests
from .solicitors import matching_firms, safe_website

OUTCODE = re.compile(r'^[A-Z]{1,2}\d[A-Z\d]?$')
FULL = re.compile(r'^([A-Z]{1,2}\d[A-Z\d]?)\s*\d[A-Z]{2}$')
BASE = 'https://api.postcodes.io'

def normalize_outcode(value):
    value = str(value).strip().upper()
    m = FULL.fullmatch(value)
    if m: return m.group(1)
    if OUTCODE.fullmatch(value): return value
    raise ValueError('Enter a UK postcode or district, for example CA1 1AA or CA1.')

def districts(postcode=None, lat=None, lon=None, radius=10000):
    if radius not in (5000, 10000, 25000):
        raise ValueError('Choose a 5, 10 or 25 km district radius.')
    if postcode is not None:
        origin = normalize_outcode(postcode)
        url = f'{BASE}/outcodes/{origin}/nearest'
        params = {'radius':radius, 'limit':100}
    else:
        try: lat, lon = float(lat), float(lon)
        except (ValueError, TypeError): raise ValueError('Invalid location coordinates.')
        if not (math.isfinite(lat) and math.isfinite(lon) and 49 <= lat <= 61 and -9 <= lon <= 3):
            raise ValueError('Location is outside the supported UK region. Enter an England or Wales postcode.')
        origin = None
        url = f'{BASE}/outcodes'
        params = {'lat':lat,'lon':lon,'radius':radius,'limit':100}
    try:
        r = requests.get(url, params=params, timeout=12)
        if r.status_code == 404: raise ValueError('Postcode district not recognised.')
        r.raise_for_status()
        items = r.json()['result'] or []
    except (requests.RequestException, KeyError, TypeError) as exc:
        raise RuntimeError('Location lookup unavailable. Try again or use exact postcode/town matching.') from exc
    codes = list(dict.fromkeys(x['outcode'].upper() for x in items if OUTCODE.fullmatch(x.get('outcode','').upper()) and set(x.get('country') or []) & {'England','Wales'}))
    if not codes: raise ValueError('No England or Wales postcode districts found in this area.')
    return codes

def nearby_firms(firms, category, codes):
    data = matching_firms(firms, category)
    # Escape all values and anchor complete postcode: CA1 must not match CA10.
    codes = list(dict.fromkeys(c for c in codes if OUTCODE.fullmatch(c)))
    if not codes: return data.iloc[:0]
    pattern = r'^(' + '|'.join(re.escape(c) for c in codes) + r')\s*\d[A-Z]{2}$'
    postcodes = data.postcode.str.strip().str.upper()
    data = data.loc[postcodes.str.fullmatch(pattern, na=False)].copy()
    data['district'] = data.postcode.str.strip().str.upper().str.extract(FULL, expand=False)
    data['district_order'] = data.district.map({c:i for i,c in enumerate(codes)})
    return data.sort_values(['district_order','practice_name'], kind='stable')

def public_rows(frame):
    rows=[]
    for row in frame.to_dict('records'):
        rows.append({k:row.get(k,'') for k in ('practice_name','sra_number','work_areas','town','postcode','county','country','phone','email','district')} | {'website':safe_website(row['website'])})
    return rows
