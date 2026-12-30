"""Read only exact public text URLs supplied by the operator."""
import http.client
import json
import os
from urllib.parse import urlsplit


def endpoint(url):
    dest = urlsplit(url)
    if (dest.scheme != 'https' or not dest.hostname or dest.username is not None
            or dest.password is not None or dest.port not in (None, 443) or dest.fragment
            or not url.isascii() or any(ord(c) <= 32 for c in url)):
        raise ValueError('invalid_https_endpoint')
    return dest


def request(url, timeout):
    dest = endpoint(url)
    path = (dest.path or '/') + ('?' + dest.query if dest.query else '')
    headers = {'Accept-Encoding': 'identity'}
    connection = http.client.HTTPSConnection(dest.hostname, timeout=timeout)
    try:
        connection.request('GET', path, headers=headers)
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError('unexpected_http_status')
        allowed = ('text/plain', 'text/markdown')
        if response.headers.get_content_type() not in allowed:
            raise ValueError('unsupported_format')
        data = response.read(1000001)
        if len(data) > 1000000:
            raise ValueError('response_too_large')
        return data.decode('utf-8')
    finally:
        connection.close()


def read(tool, args):
    urls = json.loads(os.environ.get('XIAONUAN_TEXT_URLS', '[]'))
    if tool != 'web_extract' or not isinstance(urls, list) or len(args['urls']) != 1 or args['urls'][0] not in urls:
        raise PermissionError('url_not_granted')
    url = args['urls'][0]
    text = request(url, 15)[:min(5000, args['char_limit'])].strip()
    return {'results': [{'url': url, 'content': text}]}
