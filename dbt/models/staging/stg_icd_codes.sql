{{ config(materialized='view') }}

select
    e.extraction_id::varchar(36)     as extraction_id,
    e.note_id::varchar(36)           as note_id,
    e.icd_code::varchar(10)          as icd_code,
    e.description::varchar(500)      as description,
    e.confidence::float              as confidence,
    e.extracted_at::timestamp_ntz    as extracted_at,
    e.extraction_model::varchar(100) as extraction_model,
    n.patient_id::varchar(36)        as patient_id,
    n.visit_date::date               as visit_date,
    n.note_type::varchar(50)         as note_type
from {{ source('raw', 'icd_extractions') }} e
left join {{ source('raw', 'clinical_notes') }} n
    on e.note_id = n.note_id
where e.confidence >= 0.5
