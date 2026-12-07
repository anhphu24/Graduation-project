"""Bounded source search; inspect page structure and return attribution only."""

import json
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode, urlsplit
from urllib.request import Request, urlopen

from django.core.cache import cache

from recipes.ai_service import branch_inventory
from recipes.tavily_search import (
    ENGLISH_INGREDIENTS, SearchUnavailable, is_configured,
    public_references, search_candidates,
)


class DiscoveryUnavailable(Exception):
    """The external catalogue could not be queried safely."""


# Search terms are only hints. A returned page is never treated as a verified
# ingredient match or an approved Food Rescue recipe without human review.
CUISINE_WORDS = {
    'ベトナム': 'ベトナム', 'vietnam': 'ベトナム',
    '中華': '中国', '中国': '中国', 'chinese': '中国', 'cantonese': '中国',
    '韓国': '韓国', 'korean': '韓国',
    'イタリア': 'イタリア', 'italian': 'イタリア',
    'フランス': 'フランス', 'french': 'フランス',
    '日本': '日本', '和風': '日本', 'japanese': '日本',
}
SOURCES = (
    ('ja.wikibooks.org', 0, '料理本/'),
    ('en.wikibooks.org', 102, 'Cookbook:'),
)


def _get_json(host, parameters):
    url = f'https://{host}/w/api.php?' + urlencode({
        'action': 'query', 'format': 'json', 'formatversion': 2, **parameters,
    })
    request = Request(url, headers={
        'User-Agent': 'FoodRescueGraduationProject/1.0 (https://github.com/anhphu24/Graduation-project)',
    })
    try:
        with urlopen(request, timeout=5) as response:
            if response.status != 200:
                raise DiscoveryUnavailable('External catalogue returned an error.')
            raw = response.read(64_001)
        if len(raw) > 64_000:
            raise DiscoveryUnavailable('External catalogue response is too large.')
        data = json.loads(raw)
    except (HTTPError, URLError, TimeoutError, UnicodeError, ValueError) as error:
        raise DiscoveryUnavailable('External catalogue is unavailable.') from error
    if not isinstance(data, dict) or not isinstance(data.get('query'), dict):
        raise DiscoveryUnavailable('Invalid catalogue response.')
    return data['query']


def _cuisine(title):
    lowered = title.casefold()
    return next((name for term, name in CUISINE_WORDS.items() if term in lowered), None)


def _search_source(host, namespace, prefix, term, product_id):
    query = _get_json(host, {
        'list': 'search', 'srsearch': term[:100], 'srnamespace': namespace,
        'srlimit': 8, 'srprop': '',
    })
    hits = query.get('search', [])
    if not isinstance(hits, list):
        raise DiscoveryUnavailable('Invalid catalogue search results.')
    candidates = [
        item for item in hits
        if isinstance(item, dict) and type(item.get('pageid')) is int
        and isinstance(item.get('title'), str)
        and item['title'].startswith(prefix)
        and item['title'][len(prefix):].strip()
    ][:8]
    if not candidates:
        return []
    info = _get_json(host, {
        'prop': 'info|revisions', 'inprop': 'url',
        'rvprop': 'content', 'rvslots': 'main',
        'pageids': '|'.join(str(item['pageid']) for item in candidates),
    })
    pages = info.get('pages', [])
    if not isinstance(pages, list):
        raise DiscoveryUnavailable('Invalid catalogue page metadata.')
    by_id = {
        page['pageid']: page for page in pages
        if isinstance(page, dict) and type(page.get('pageid')) is int
    }
    references = []
    for item in candidates:
        page = by_id.get(item['pageid'])
        if not page or page.get('title') != item['title']:
            continue
        revisions = page.get('revisions', [])
        if not isinstance(revisions, list) or not revisions or not isinstance(revisions[0], dict):
            continue
        slots = revisions[0].get('slots')
        main = slots.get('main') if isinstance(slots, dict) else None
        content = main.get('content', '') if isinstance(main, dict) else ''
        if not isinstance(content, str):
            continue
        if host.startswith('ja.'):
            recipe_sections = '材料' in content and ('作り方' in content or '調理法' in content)
        else:
            lowered = content.casefold()
            recipe_sections = 'ingredients' in lowered and any(
                section in lowered for section in ('procedure', 'directions', 'preparation', 'method'))
        if not recipe_sections:
            continue
        url = page.get('fullurl')
        if not isinstance(url, str) or len(url) > 500:
            continue
        try:
            parsed = urlsplit(url)
        except ValueError:
            continue
        page_title = unquote(parsed.path.removeprefix('/wiki/')).replace('_', ' ')
        if (parsed.scheme != 'https' or parsed.netloc != host
                or not parsed.path.startswith('/wiki/')
                or page_title != item['title'] or parsed.query or parsed.fragment):
            continue
        original = item['title'][len(prefix):].strip()
        if host.startswith('ja.') and original.endswith('料理'):
            # Regional cuisine overview pages are not individual recipes.
            continue
        references.append({
            'source_title': item['title'],
            'source_url': url,
            'source_site': 'Wikibooks',
            'original_dish_name': original,
            'cuisine': _cuisine(original),
            'search_product_id': product_id,
        })
    return references


def discover_references(branch_id, product_ids=()):
    """Find source links; do not import or approve external recipe content."""
    if len(product_ids) > 1:
        raise ValueError('Choose one starting product for source search.')
    inventory = branch_inventory(branch_id, product_ids)
    by_id = {item['product_id']: item for item in inventory}
    if not set(product_ids).issubset(by_id):
        raise ValueError('Selected products must be available at this branch.')
    if not inventory:
        return []
    selected = by_id[product_ids[0]] if product_ids else inventory[0]
    if is_configured():
        try:
            matches = search_candidates(branch_id, inventory, product_ids)
        except SearchUnavailable:
            matches = []
        if matches:
            return public_references(matches)
    key = f'food-rescue-wikibooks:{branch_id}:{selected["product_id"]}'
    cached = cache.get(key)
    if cached is not None:
        return cached
    references = []
    for host, namespace, prefix in SOURCES:
        if host.startswith('ja.'):
            term = f'{selected["name"]} レシピ'
        else:
            translated = ENGLISH_INGREDIENTS.get(selected['name'])
            if not translated:
                continue
            term = translated
        try:
            references.extend(_search_source(
                host, namespace, prefix, term, selected['product_id']))
        except DiscoveryUnavailable:
            # A rate limit or outage must not trigger another source request.
            break
    # Keep both languages when available, with Japanese-language references first.
    result = references[:12]
    cache.set(key, result, timeout=600)
    return result
