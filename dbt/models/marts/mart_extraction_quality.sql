{{ config(materialized='table') }}

with low_conf as (
    select
        note_id,
        count(*) as low_confidence_count
    from {{ ref('stg_icd_codes') }}
    where confidence < 0.7
    group by 1
)

select
    nc.note_id,
    cn.source_file,
    cn.note_type,
    nc.icd_extraction_count + nc.med_extraction_count + nc.diag_extraction_count
        as total_extractions,
    round(nc.avg_confidence, 4)                             as avg_confidence,
    coalesce(lc.low_confidence_count, 0)                   as low_confidence_count,
    nc.completeness_score,
    nc.has_patient_id,
    nc.avg_confidence < 0.6                                 as needs_review
from {{ ref('int_note_completeness') }} nc
left join {{ ref('stg_clinical_notes') }} cn on nc.note_id = cn.note_id
left join low_conf lc                        on nc.note_id = lc.note_id
order by nc.avg_confidence asc
