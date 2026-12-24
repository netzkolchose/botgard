import datetime
import os
import shutil
import subprocess
import select
import tempfile
from pathlib import Path

from django.template import Context, loader
from django.utils.translation import gettext_lazy as _
from django.conf import settings

from seedcatalog.models import SeedCatalog


def render_catalog(request, catalog: SeedCatalog):

    seeds = catalog.seed.all().order_by(
        'species__family__family',
        'species__family__genus', 'species__species',
        'species__subspecies', 'species__variety'
    )
    ctx = {
        "catalog": catalog,
        "seeds": seeds,
    }
    t = loader.get_template('seedcatalog/latex/catalog.tex')
    tex_content = t.render(ctx)

    with tempfile.TemporaryDirectory("botgard-catalog") as work_dir:
        work_dir = Path(work_dir)
        filename = work_dir / "catalog.tex"
        filename.write_text(tex_content)

        program_output = [
            f"{datetime.datetime.now().replace(microsecond=0)}\n",
        ]

        # TODO: ask sh why this runs two times
        for i in range(2):
            program_output.append(f"\n\nrun #{i+1}:\n\n")

            proc = subprocess.Popen(
                [
                    "pdflatex",
                    "-interaction=nonstopmode",
                    "-file-line-error",
                    "-output-format", "pdf",
                    str(filename)
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=work_dir,
            )
            proc.wait()

            if outp := proc.stderr.read():
                program_output.append("stderr:\n" + outp.decode("utf-8", errors="ignore"))
            if outp := proc.stdout.read():
                program_output.append("stdout:\n" + outp.decode("utf-8", errors="ignore"))

        pdf_filename = work_dir / "catalog.pdf"
        pdf_target_filename = Path(settings.MEDIA_ROOT) / "pdf/catalog" / f"catalog-{catalog.pk}.pdf"
        try:
            pdf_target_filename.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(pdf_filename, pdf_target_filename)
        except:
            program_output.append("ERROR: %s\n" % (_("Could not move %(pdf)s to %(targetpdf)s") % {
                "pdf": pdf_filename,
                "targetpdf": pdf_target_filename,
            }))

    catalog.debug_output = "\n".join(program_output)
    catalog.save()
