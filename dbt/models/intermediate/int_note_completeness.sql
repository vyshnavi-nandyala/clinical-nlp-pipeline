{{ config(materialized='table') }}

with icd_counts as (
    select
        note_id,
        count(*)       as icd_count,
        avg(confidence) as avg_icd_confidence
    from {{ ref('stg_icd_codes') }}
    group by 1
),

med_counts as (
    select
        note_id,
        count(*) as med_count
    from {{ ref('stg_medications') }}
    group by 1
),

diag_counts as (
    select
        note_id,
        count(*) as diag_count
    from {{ ref('stg_diagnoses') }}
    group by 1
)

select
    n.note_id,
    n.patient_id,
    n.note_type,
    n.source_file,
    n.visit_date,
    coalesce(i.icd_count, 0)           as icd_extraction_count,
    coalesce(m.med_count, 0)           as med_extraction_count,
    coalesce(d.diag_count, 0)          as diag_extraction_count,
    coalesce(i.avg_icd_confidence, 0)  as avg_confidence,
    case when n.patient_id is not null then true else false end as has_patient_id,
    least(1.0,
        (
            coalesce(i.icd_count, 0)  * 0.4
          + coalesce(m.med_count, 0)  * 0.3
          + coalesce(d.diag_count, 0) * 0.3
        ) / 5.0
    ) as completeness_score
from {{ ref('stg_clinical_notes') }} n
left join icd_counts  i on n.note_id = i.note_id
left join med_counts  m on n.note_id = m.note_id
left join diag_counts d on n.note_id = d.note_id
