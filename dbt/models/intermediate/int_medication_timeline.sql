{{ config(materialized='table') }}

with med_with_dates as (
    select
        m.extraction_id,
        m.note_id,
        m.medication_name,
        m.dosage,
        m.frequency,
        m.route,
        m.patient_id,
        m.visit_date
    from {{ ref('stg_medications') }} m
    where m.patient_id is not null
),

with_lag as (
    select
        extraction_id,
        note_id,
        medication_name,
        dosage,
        frequency,
        route,
        patient_id,
        visit_date,
        lag(visit_date) over (
            partition by patient_id, medication_name
            order by visit_date asc nulls last
        ) as prev_visit_date
    from med_with_dates
)

select
    extraction_id,
    note_id,
    medication_name,
    dosage,
    frequency,
    route,
    patient_id,
    visit_date,
    prev_visit_date,
    datediff('day', prev_visit_date, visit_date) as days_since_last_prescription
from with_lag
