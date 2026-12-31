# History & Changes

The version number is semantic. Changes mean:
- Major version: We don't know yet. Probably something huge like squashing all database migrations into one file
- Minor version: There are new database migration files.
- Patch version: Can mean any of
  - package version updates
  - new features
  - fixes

## v3.3.0 (2026/12)
- security fixes:
  - csrf protection for edit-seed and ticket views
  - autocomplete protection 
  - remove pickle-fields from database
  - no use of eval()
  - no url fetching by weasyprint

## v3.2.0 (2026/12)
- fix updating individual "is alive" and the autplantings-audit when editing or deleting outplantings
- increase custom property text length to 1024
- allow hiding names of departments (just display code) with configuration `hide_department_name` 


## v3.1.2 (2026/12)
- a few package security upgrades (django, pillow, requests, ...)
- drop python 3.10 support (newest pillow requires 3.11)

## v3.1.1 (2026/12)

- track outplanting audits on individual when editing single outplanting
- fix autocomplete in table headers for date fields
- outplantings table
  - fix autocomplete for family/genus
  - add create-label column 

## v3.1.0 (2026/12)

- custom properties
  - admins can define new fields for almost all models in BotGard (types: text, select, bool, user)
- entry model
  - same as individual but without any required fields (except for accession number).
    can be converted to an individual later
- dispatch model
  - records shipments of plants to other gardens
- literature model
  - literature can be assigned to species and individuals
- project model
  - assignable to individuals, entries and dispatches.
- herbarium models
  - catalog specimens in one or more herbaria
- labels
  - labels available for gardens, entries, individuals, outplantings and herbarium specimens
  - new label formats: 
    - CSV/Excel: define column names and contents via template, render to CSV or XLS 
    - HTML: use html/css to style the labels, render to PDF. Supports multi-page labels
  - in table mass actions: join multiple labels in ZIP file or multi-page PDF
- autocomplete
  - in table headers only autocomplete to values that are actually referenced in the table (not all values that exist)
- gis / geo locations
  - departments and territories can store gis polygons of their boundaries
  - outplantings can store gis location
  - individuals can store found-coordinates 
- permissions
  - individual found-coordinates are hidden by a special permission
    (implemented with generic new `Model.field_permissions` attribute)
  - users with only individual-read permission and outplanting-write permission 
    can still edit outplantings in individual changeview
- auditing
  - all models store created_date/created_by & modified_date/modified_by
    (can be filtered for in all tables)
  - individuals store a determination audit, so changes to species fields are logged with user and date
  - changes to outplantings are audited. visible in individual history view.  
  - fix django log entries recording changes that did not actually happen 

## v3.0.2 (2021/12)
initial public release
