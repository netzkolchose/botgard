import datetime
import traceback

from django.template import Context, loader
from django.http import HttpResponse, HttpResponseRedirect
from django.utils.translation import gettext_lazy as _
from django.shortcuts import render, get_object_or_404
from django.views.decorators.http import require_POST, require_http_methods
from seedcatalog.models import *
from individuals.models import *
from tools.permissions import permission_required
from tools.admin_extensions import minimal_admin_context

from seedcatalog.rendering import render_catalog


@permission_required("seedcatalog.view_seedcatalog")
def edit_seeds(request, forId):
    catalog = get_object_or_404(SeedCatalog, pk=forId)

    seeds_included = catalog.seed.all()

    seeds_available = (
        Individual.objects.exclude(pk__in=seeds_included.values_list("pk", flat=True))
    )
    num_all_seeds = seeds_available.count()

    show_all = "all" in request.GET and not catalog.is_finalized

    if not show_all:
        seeds_available = seeds_available.filter(seed_available=True)

    ctx = minimal_admin_context(
        request, SeedCatalog,
        title=(
            (_("Show seeds in catalog") if catalog.is_finalized else _("Edit seeds in catalog"))
            + f": {catalog}"
        ),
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


@permission_required("seedcatalog.view_seedcatalog")
def render_view(request, catalogId):
    try:
        catalog = SeedCatalog.objects.get(id=catalogId)
    except SeedCatalog.DoesNotExist:
        return HttpResponse(_("Unknown seed catalog %s") % str(catalogId), status=404)

    fn = catalog.pdf_filename
    file_date = None
    if fn.is_file():
        file_date = datetime.datetime.fromtimestamp(fn.stat().st_mtime)

    ctx = minimal_admin_context(
        request, SeedCatalog,
        title=_("Render {catalog}").format(catalog=str(catalog)),
        extra={
            'catalog': catalog,
            'hash': escape(datetime.datetime.now().replace(microsecond=0).isoformat()),
            'num_seeds': catalog.seed.all().count(),
            'file_name': fn.name,
            'file_date': file_date,
        }
    )

    return render(request, "seedcatalog/render.html", ctx)


@require_POST
@permission_required("seedcatalog.change_seedcatalog")
def render_request(request, catalogId):
    try:
        catalog = SeedCatalog.objects.get(id=catalogId)
    except SeedCatalog.DoesNotExist:
        return HttpResponse(_("Unknown seed catalog %s") % str(catalogId), status=404)

    try:
        render_catalog(request, catalog)
    except Exception as e:
        traceback.print_exc()
        catalog.debug_output = f"{datetime.datetime.now().replace(microsecond=0)}: {type(e).__name__}: {e}"
        catalog.save()

    return HttpResponseRedirect(
        reverse("seedcatalog:render", args=(catalog.pk,))
    )
    #return HttpResponseRedirect(reverse("admin:seedcatalog_seedcatalog_changelist"))


@require_POST
@permission_required("seedcatalog.add_seedcatalog")
def duplicate_catalog_request(request, catalogId):
    try:
        catalog = SeedCatalog.objects.get(id=catalogId)
    except:
        return HttpResponse(_("Unknown seed catalog %s") % str(catalogId), status=404)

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
        return HttpResponse(_("Unknown seed catalog %s") % str(catalogId), status=404)

    if "seedcatalog.can_finalize_catalog" not in request.user.get_all_permissions():
        ctx = minimal_admin_context(request, SeedCatalog)
        ctx["error"] = _("Sorry, you do not have the permission to finalize the catalog.")
        ctx["page_content"] = '<a href="%s" class="button">%s</a>' % (
            reverse("admin:seedcatalog_seedcatalog_change", args=(catalog.id,)),
            _("Return to catalog")
        )
        return render(request, ctx["admin_base_tmpl"], ctx, status=403)

    catalog.is_finalized = not catalog.is_finalized
    catalog.save()

    return HttpResponseRedirect(
        reverse("admin:seedcatalog_seedcatalog_change", args=(catalog.id,))
    )
