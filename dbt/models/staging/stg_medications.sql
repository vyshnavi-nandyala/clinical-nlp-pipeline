{{ config(materialized='view') }}

select
    m.extraction_id::varchar(36)    as extraction_id,
    m.note_id::varchar(36)          as note_id,
    m.medication_name::varchar(200) as medication_name,
    m.dosage::varchar(100)          as dosage,
    m.frequency::varchar(100)       as frequency,
    m.route::varchar(100)           as route,
    m.extracted_at::timestamp_ntz   as extracted_at,
    n.patient_id::varchar(36)       as patient_id,
    n.visit_date::date              as visit_date,
    n.note_type::varchar(50)        as note_type
from {{ source('raw', 'medication_extractions') }} m
left join {{ source('raw', 'clinical_notes') }} n
    on m.note_id = n.note_id
