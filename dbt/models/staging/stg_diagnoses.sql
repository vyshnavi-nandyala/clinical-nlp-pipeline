{{ config(materialized='view') }}

select
    d.extraction_id::varchar(36)   as extraction_id,
    d.note_id::varchar(36)         as note_id,
    d.diagnosis_text::varchar(500) as diagnosis_text,
    d.icd_code::varchar(10)        as icd_code,
    d.status::varchar(20)          as status,
    d.extracted_at::timestamp_ntz  as extracted_at,
    n.patient_id::varchar(36)      as patient_id,
    n.visit_date::date             as visit_date,
    n.note_type::varchar(50)       as note_type
from {{ source('raw', 'diagnosis_extractions') }} d
left join {{ source('raw', 'clinical_notes') }} n
    on d.note_id = n.note_id
