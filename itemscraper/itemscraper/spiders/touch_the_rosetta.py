# -*- coding: utf-8 -*-

# Copyright (C) 2020 The Dofus Fashionista
# 
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
# 
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
# 
# You should have received a copy of the GNU Lesser General Public License
# along with this program; if not, write to the Free Software Foundation,
# Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

import scrapy
from itemscraper.items import ItemscraperTranslatedItem
from scrapy import Request
from fashionistapulp.structure import get_structure

MODE = 'equip'

BASE_URLS_EN = {
    'mounts': 'https://www.dofus-touch.com/en/mmorpg/encyclopedia/mounts/%d-x',
    'equip': 'https://www.dofus-touch.com/en/mmorpg/encyclopedia/equipment/%d-x',
    'set': 'https://www.dofus-touch.com/en/mmorpg/encyclopedia/sets/%d-x',
}
BASE_URLS = {
    'mounts': [
        'https://www.dofus-touch.com/pt/mmorpg/enciclopedia/montarias/%d-x',
        'https://www.dofus-touch.com/fr/mmorpg/encyclopedie/montures/%d-x',
        'https://www.dofus-touch.com/de/mmorpg/leitfaden/reittiere/%d-x',
        'https://www.dofus-touch.com/es/mmorpg/enciclopedia/monturas/%d-x',
        'https://www.dofus-touch.com/it/mmorpg/enciclopedia/cavalcature/%d-x',
    ],
    'equip': [
        'https://www.dofus-touch.com/pt/mmorpg/enciclopedia/equipamentos/%d-x',
        'https://www.dofus-touch.com/fr/mmorpg/encyclopedie/equipements/%d-x',
        'https://www.dofus-touch.com/de/mmorpg/leitfaden/ausruestung/%d-x',
        'https://www.dofus-touch.com/es/mmorpg/enciclopedia/equipos/%d-x',
        'https://www.dofus-touch.com/it/mmorpg/enciclopedia/equipaggiamenti/%d-x',
    ],
    'set': [
        'https://www.dofus-touch.com/pt/mmorpg/enciclopedia/conjuntos/%d-x',
        'https://www.dofus-touch.com/fr/mmorpg/encyclopedie/panoplies/%d-x',
        'https://www.dofus-touch.com/de/mmorpg/leitfaden/sets/%d-x',
        'https://www.dofus-touch.com/es/mmorpg/enciclopedia/sets/%d-x',
        'https://www.dofus-touch.com/it/mmorpg/enciclopedia/panoplie/%d-x',
    ],
}

IDS = {}
IDS['equip'] = []
IDS['set'] = []
structure = get_structure()
a = 0
for item in structure.get_available_items_list(dofus_touch=True):
    if item.type != structure.get_type_id_by_name('Pet'):
        ankama_id = item.ankama_id
        if ankama_id and a < 15:
            a = a + 1
            IDS['equip'].append(ankama_id)

a = 0
for each_set in structure.get_sets_list(dofus_touch=True):
    ankama_id = each_set.ankama_id
    if ankama_id and a < 15:
        a = a + 1
        IDS['set'].append(ankama_id)
        



START_URLS = [BASE_URLS_EN[MODE] % page_id
              for page_id in IDS[MODE]]

class RosettaSpider(scrapy.Spider):
    name = "touch-the-rosetta"
    download_delay=1
    allowed_domains = ["dofus.com"]
    start_urls = START_URLS

    def parse(self, response):
        title = response.xpath('//title/node()')[0].extract().strip()
        url = response.request.url
        reverse_id = int(url.split('/')[-1].split('-')[0])
        
        item = ItemscraperTranslatedItem()
        item['url'] = url
        item['localized_name'] = title.split(' - ')[0]
        yield item
        if '/en/' in response.request.url:
            for base_url in BASE_URLS[MODE]:
                yield Request(base_url % reverse_id, callback = self.parse)
