"""Django admin registrations for CRM incidents and audit notes."""

from django.contrib import admin

from apps.crm.models import IncidentNote, PriceIncident


class IncidentNoteInline(admin.TabularInline[IncidentNote, PriceIncident]):
    model = IncidentNote
    extra = 0
    readonly_fields = ("author", "note_type", "body", "created_at")


@admin.register(PriceIncident)
class PriceIncidentAdmin(admin.ModelAdmin[PriceIncident]):
    list_display = ("title", "incident_type", "severity", "status", "assigned_to", "created_at")
    list_filter = ("status", "severity", "incident_type")
    search_fields = ("title", "listing__product__sku")
    inlines = (IncidentNoteInline,)
