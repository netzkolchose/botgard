from django.template import Context, loader
from django.http import HttpResponse, HttpResponseRedirect
from django.utils.translation import gettext_lazy as _
from django.shortcuts import render, get_object_or_404
from django.views.decorators.http import require_POST, require_http_methods
from seedcatalog.models import *
from individuals.models import *
from tools.permissions import permission_required
from tools.admin_extensions import minimal_admin_context


@permission_required("seedcatalog.change_seedcatalog")
def edit_seeds(request, forId):
    show_all = "all" in request.GET

    catalog = get_object_or_404(SeedCatalog, pk=forId)

    seeds_included = catalog.seed.all()

    seeds_available = (
        Individual.objects.exclude(pk__in=seeds_included.values_list("pk", flat=True))
    )
    num_all_seeds = seeds_available.count()

    if not show_all:
        seeds_available = seeds_available.filter(seed_available=True)

    ctx = minimal_admin_context(
        request, SeedCatalog,
        title=_("Samen im Katalog bearbeiten"),
        extra={
            'seeds_included': seeds_included,
            'seeds_available': seeds_available,
            'catalog': catalog,
            'show_all': show_all,
            'num_indis': num_all_seeds,
        }
    )

    return render(request, "seedcatalog/edit_page.html", ctx)


@require_POST
@permission_required("seedcatalog.change_seedcatalog")
def remove_seed_from_catalog(request, seedId, catalogId):
    return edit_seed_action(request, catalogId, "remove", seedId)


@require_POST
@permission_required("seedcatalog.change_seedcatalog")
def remove_all_seeds_from_catalog(request, catalogId):
    return edit_seed_action(request, catalogId, "remove_all")


@require_POST
@permission_required("seedcatalog.change_seedcatalog")
def add_seed_to_current_catalog(request, seedId):
    try:
        catalog = SeedCatalog.objects.latest('pk')
    except:
        return HttpResponse(status=404)

    return edit_seed_action(request, catalog.pk, "add", seedId)


@require_POST
@permission_required("seedcatalog.change_seedcatalog")
def add_seed_to_catalog(request, seedId, catalogId):
    return edit_seed_action(request, catalogId, "add", seedId)


def edit_seed_action(
        request,
        catalogId: int,
        action: str,
        seedId: Optional[int] = None,
):
    catalog = get_object_or_404(SeedCatalog, pk=catalogId)

    if catalog.is_finalized:
        return HttpResponse(status=400)

    seed = None
    if seedId is not None:
        seed = get_object_or_404(Individual, pk=seedId)

    if action == "add":
        catalog.seed.add(seed)
        #catalog.save()

    elif action == "remove":
        catalog.seed.remove(seed)

    elif action == "remove_all":
        catalog.seed.clear()
        return HttpResponseRedirect(reverse("seedcatalog:edit_seeds", args=(catalog.pk, )))

    return HttpResponse(status=204)


def generate_catalog(request, catalog: SeedCatalog):
    import os
    import shutil
    import subprocess
    import select

    seeds = catalog.seed.all().exclude(seed_available=False).order_by(
        'species__family__family',
        'species__family__genus', 'species__species',
        'species__subspecies', 'species__variety'
    )
    c = {
        "catalog": catalog,
        "seeds": seeds,
    }
    t = loader.get_template('seedcatalog/latex/catalog.tex')
    texContent = t.render(c)

    texDirectory = os.path.join(settings.MEDIA_ROOT, "pdf/catalog/temp")
    workingDirectory = os.path.join(texDirectory, request.COOKIES['sessionid'])
    if os.path.exists(workingDirectory):
        shutil.rmtree(workingDirectory)
    os.makedirs(workingDirectory)
    #os.chdir(workingDirectory)

    filename = os.path.join(
        workingDirectory,
        "%s.%s" % ("catalog", "tex"),
    )

    with open(filename, "w") as fp:
        fp.write(texContent)

    p = subprocess.Popen(
        """
        cd %(wdir)s
        echo /usr/bin/pdflatex -interaction=nonstopmode -file-line-error -output-format pdf %(fn)s
        cd %(wdir)s
        echo "first run:"
        /usr/bin/pdflatex -interaction=nonstopmode -file-line-error -output-format pdf %(fn)s
        echo "second run:"
        /usr/bin/pdflatex -interaction=nonstopmode -file-line-error -output-format pdf %(fn)s
        """ % {
            "wdir": workingDirectory,
            "fn": filename,
        },
        shell=True, stdout=subprocess.PIPE)

    fd_out = p.stdout.fileno()

    poll_object = select.poll()
    poll_object.register(fd_out, select.POLLIN)

    stdoutString, stderrString = b"", b""

    while p.poll() is None:
        for fd, mask in poll_object.poll(100):
            if mask & select.POLLIN:
                if fd == fd_out:
                    stdoutString += os.read(fd, 65535)

    pdfPath = os.path.join(workingDirectory, "catalog.pdf")
    pdfTargetFn = "catalog-%s.pdf" % catalog.id
    pdfTarget = os.path.join(settings.MEDIA_ROOT, "pdf/catalog", pdfTargetFn)

    debugtxt = ""

    # copy pdf output to /media/pdf/catalog
    try:
        os.remove(pdfTarget)
    except:
        pass
    try:
        shutil.move(pdfPath, pdfTarget)
    except:
        debugtxt += "ERROR: %s\n" % (_("Could not move %(pdf)s to %(targetpdf)s") % {
                                        "pdf": pdfPath,
                                        "targetpdf": pdfTarget })
    # remove temp traces..
    os.chdir(settings.BASE_DIR)
    try:
        shutil.rmtree(workingDirectory)
    except:
        pass

    if stderrString:
        debugtxt += "STDERR: %s\n" % stderrString
    debugtxt += "STDOUT: %s\n" % stdoutString

    catalog.debug_output = debugtxt
    catalog.save()


@require_POST
@permission_required("seedcatalog.change_seedcatalog")
def generate_request(request, catalogId):

    try:
        catalog = SeedCatalog.objects.get(id=catalogId)
    except SeedCatalog.DoesNotExist:
        return HttpResponse(_("Unknown seed catalog %s") % str(catalogId))

    generate_catalog(request, catalog)

    return HttpResponseRedirect(reverse("admin:seedcatalog_seedcatalog_changelist"))


@permission_required("seedcatalog.change_seedcatalog")
def debug_view(request, catalogId):
    try:
        catalog = SeedCatalog.objects.get(id=catalogId)
    except SeedCatalog.DoesNotExist:
        return HttpResponse(_("Unknown seed catalog %s") % str(catalogId))

    ctx = minimal_admin_context(request, SeedCatalog, _("LateX debug output"))
    if catalog.debug_output:
        ctx["page_content"] = "<pre>%s</pre>" % escape(
            catalog.debug_output.replace("\\n", "\n")
        )
    return render(request, ctx["admin_base_tmpl"], ctx)


@require_POST
@permission_required("seedcatalog.change_seedcatalog")
def duplicate_catalog_request(request, catalogId):
    try:
        catalog = SeedCatalog.objects.get(id=catalogId)
    except:
        return HttpResponse(_("Unknown seed catalog %s") % str(catalogId))

    new_catalog = catalog.create_duplicate()

    return HttpResponseRedirect(
        reverse("admin:seedcatalog_seedcatalog_change", args=(new_catalog.id,))
    )


@require_POST
@permission_required("seedcatalog.change_seedcatalog")
def finalize_catalog_request(request, catalogId):
    try:
        catalog = SeedCatalog.objects.get(id=catalogId)
    except SeedCatalog.DoesNotExist:
        return HttpResponse(_("Unknown seed catalog %s") % str(catalogId))

    if "seedcatalog.can_finalize_catalog" not in request.user.get_all_permissions():
        ctx = minimal_admin_context(request, SeedCatalog)
        ctx["error"] = _("Sorry, you do not have the permission to finalize the catalog.")
        ctx["page_content"] = '<a href="%s" class="button">%s</a>' % (
            reverse("admin:seedcatalog_seedcatalog_change", args=(catalog.id,)),
            _("Return to catalog")
        )
        return render(request, ctx["admin_base_tmpl"], ctx)

    catalog.is_finalized = not catalog.is_finalized
    catalog.save()

    return HttpResponseRedirect(
        reverse("admin:seedcatalog_seedcatalog_change", args=(catalog.id,))
    )
