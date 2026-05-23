{{ config(materialized='table') }}

with visits as (
    select
        patient_id,
        max(visit_date) as last_visit_date
    from {{ ref('stg_clinical_notes') }}
    where patient_id is not null
    group by 1
),

conditions as (
    select
        patient_id,
        count(*)                   as active_condition_count,
        array_agg(distinct icd_code) as unique_icd_codes
    from {{ ref('int_patient_conditions') }}
    group by 1
),

medications as (
    select
        patient_id,
        count(distinct medication_name) as total_medications
    from {{ ref('int_medication_timeline') }}
    group by 1
)

select
    v.patient_id,
    coalesce(c.active_condition_count, 0)                  as active_condition_count,
    coalesce(m.total_medications, 0)                        as total_medications,
    coalesce(c.unique_icd_codes, array_construct())         as unique_icd_codes,
    v.last_visit_date,
    datediff('day', v.last_visit_date, current_date())      as days_since_last_visit
from visits v
left join conditions  c on v.patient_id = c.patient_id
left join medications m on v.patient_id = m.patient_id
order by v.last_visit_date desc
