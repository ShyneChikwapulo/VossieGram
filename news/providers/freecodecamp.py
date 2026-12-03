from xml.etree.ElementTree import ParseError  # only the exception type; parsing is done by defusedxml

from defusedxml import ElementTree as DefusedET
from defusedxml.common import DefusedXmlException

from news.items import Item
from news.text import plain_text, truncate

from .base import ProviderError
from .common import clean_url, parse_rfc822
from .http import get_content

FEED_URL = 'https://www.freecodecamp.org/news/rss/'
FEED_ACCEPT = 'application/rss+xml, application/xml;q=0.9, */*;q=0.8'
SUMMARY_LIMIT = 300
DC = '{http://purl.org/dc/elements/1.1/}'
MEDIA = '{http://search.yahoo.com/mrss/}'


class FreeCodeCampProvider:
    """Recent tutorials from the freeCodeCamp news site, through its public RSS feed.

    The feed also carries each article's full text; only the title, a short description, the
    link, author, image and tags are read, and the rest is ignored. The XML comes from the
    network, so it is parsed with defusedxml, which refuses entity-expansion and external-entity
    tricks.
    """

    name = 'freecodecamp'
    requires_topic = False  # everything on the site is about programming

    def fetch(self):
        return self.parse_feed(get_content(FEED_URL, accept=FEED_ACCEPT))

    def parse_feed(self, content):
        try:
            root = DefusedET.fromstring(content)
        except (ParseError, DefusedXmlException, ValueError) as error:
            raise ProviderError('the feed is not valid XML') from error
        channel = root.find('channel') if root.tag == 'rss' else None
        if channel is None:
            raise ProviderError('unexpected feed shape')
        return [item for element in channel.findall('item') if (item := self.parse(element))]

    def parse(self, element):
        """Map one <item> to an Item, or None if it is not usable."""
        title = ' '.join(self._text(element, 'title').split())  # titles are plain text
        url = clean_url(self._text(element, 'link'))
        published_at = parse_rfc822(self._text(element, 'pubDate'))
        if not title or not url or published_at is None:
            return None

        return Item(
            source=self.name,
            external_id=self._text(element, 'guid') or url,
            title=title,
            url=url,
            published_at=published_at,
            summary=truncate(plain_text(self._text(element, 'description')), SUMMARY_LIMIT),
            image_url=self._image(element),
            author=plain_text(self._text(element, DC + 'creator')),
            tags=tuple(
                tag for category in element.findall('category')
                if category.text and (tag := ' '.join(category.text.split()).lower())
            ),
        )

    @staticmethod
    def _text(element, tag):
        child = element.find(tag)
        return child.text.strip() if child is not None and child.text else ''

    @staticmethod
    def _image(element):
        for media in element.findall(MEDIA + 'content'):
            if media.get('medium', 'image') == 'image' and (url := clean_url(media.get('url'))):
                return url
        return ''
