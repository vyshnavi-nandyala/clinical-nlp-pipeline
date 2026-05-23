{{ config(materialized='view') }}

select
    note_id::varchar(36)           as note_id,
    patient_id::varchar(36)        as patient_id,
    note_text::text                as note_text,
    source_file::varchar(500)      as source_file,
    lower(note_type)::varchar(50)  as note_type,
    visit_date::date               as visit_date,
    loaded_at::timestamp_ntz       as loaded_at
from {{ source('raw', 'clinical_notes') }}
