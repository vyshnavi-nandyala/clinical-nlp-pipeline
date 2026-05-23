{{ config(materialized='table') }}

with active_diagnoses as (
    select
        d.note_id,
        d.diagnosis_text,
        d.icd_code,
        d.status,
        d.patient_id,
        d.visit_date
    from {{ ref('stg_diagnoses') }} d
    where d.status = 'active'
      and d.patient_id is not null
),

icd_enriched as (
    select
        ad.patient_id,
        ad.icd_code,
        ad.diagnosis_text,
        ad.status,
        ad.visit_date,
        coalesce(ic.description, ad.diagnosis_text) as description,
        coalesce(ic.confidence, 0.0)                as confidence,
        row_number() over (
            partition by ad.patient_id, ad.icd_code
            order by ad.visit_date desc nulls last
        ) as rn
    from active_diagnoses ad
    left join {{ ref('stg_icd_codes') }} ic
        on ad.note_id = ic.note_id
       and ad.icd_code = ic.icd_code
),

deduped as (
    select
        patient_id,
        icd_code,
        description,
        diagnosis_text,
        status,
        confidence,
        visit_date as most_recent_visit_date
    from icd_enriched
    where rn = 1
)

select * from deduped
