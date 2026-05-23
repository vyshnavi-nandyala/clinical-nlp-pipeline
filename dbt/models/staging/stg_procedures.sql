{{ config(materialized='view') }}

select
    p.extraction_id::varchar(36)   as extraction_id,
    p.note_id::varchar(36)         as note_id,
    p.procedure_name::varchar(300) as procedure_name,
    p.cpt_code::varchar(10)        as cpt_code,
    p.procedure_date::date         as procedure_date,
    p.extracted_at::timestamp_ntz  as extracted_at,
    n.patient_id::varchar(36)      as patient_id,
    n.visit_date::date             as visit_date,
    n.note_type::varchar(50)       as note_type
from {{ source('raw', 'procedure_extractions') }} p
left join {{ source('raw', 'clinical_notes') }} n
    on p.note_id = n.note_id
