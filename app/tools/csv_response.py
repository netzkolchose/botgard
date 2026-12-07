import csv
import io
from typing import List, Any

import xlwt
from django.http import HttpResponse


def csv_response(filename: str, headers: List[str], rows: List[list[Any]]):

    response = HttpResponse(content_type="text/csv")
    response['Content-Disposition'] = 'attachment; filename="%s"' % filename

    csv_writer = csv.writer(
        response,
        delimiter=",",
        doublequote='"',
        escapechar='\\',
        lineterminator='\n',
        quotechar='"',
        quoting=csv.QUOTE_ALL,
    )

    csv_writer.writerow(headers)
    csv_writer.writerows(rows)

    return response


def xlsx_response(
        filename: str,
        headers: List[str],
        rows: List[list[Any]],
        sheet_name: str = "1",
        min_col_width: int = 5,
):
    headers = [str(h) for h in headers]

    book = xlwt.Workbook(encoding="utf-8")
    sheet = book.add_sheet(sheet_name)
    bold = xlwt.easyxf("font: bold on")

    max_widths = [min_col_width] * len(headers)

    for x, val in enumerate(headers):
        sheet.write(0, x, val, bold)
        max_widths[x] = max(max_widths[x], len(str(val)))

    for y, row in enumerate(rows):
        for x, val in enumerate(row):
            sheet.write(y + 1, x, val)
            max_widths[x] = max(max_widths[x], len(str(val)))

    for x, w in enumerate(max_widths):
        sheet.col(x).width = 256 * max(min_col_width, min(255, w))

    buffer = io.BytesIO()
    book.save(buffer)
    content = buffer.getvalue()

    response = HttpResponse(content_type="application/vnd.ms-excel")
    response['Content-Disposition'] = 'attachment; filename="%s"' % filename
    response.write(content)

    return response

