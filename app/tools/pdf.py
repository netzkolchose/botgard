from io import BytesIO

from django.http import HttpResponse

import weasyprint


def create_pdf_response(filename):
    """
    Creates a HttpResponse object for delivering a PDF.
    The response will be a file attachment
    :param filename: The name of the file attachment
    :return: HttpResponse ready to be written to
    """
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="%s"' % filename

    return response


class NoFetcher(weasyprint.URLFetcher):

    UNITTEST_LOG_URLS = False
    LOGGED_URLS = []

    def fetch(self, url, headers=None):
        if self.UNITTEST_LOG_URLS:
            self.LOGGED_URLS.append(url)
        return weasyprint.urls.URLFetcherResponse(url)


def render_html_to_pdf(markup: str) -> bytes:
    renderer = weasyprint.HTML(
        string=markup,
        url_fetcher=NoFetcher(),
    )

    fp = BytesIO()
    renderer.write_pdf(fp)
    fp.seek(0)

    return fp.read()
