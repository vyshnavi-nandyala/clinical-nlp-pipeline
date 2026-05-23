{{ config(materialized='table') }}

with base as (
    select
        icd_code,
        description,
        left(icd_code, 1)                   as icd_chapter,
        note_id,
        patient_id,
        date_trunc('week', extracted_at)    as week
    from {{ ref('stg_icd_codes') }}
    where extracted_at is not null
),

weekly as (
    select
        icd_code,
        description,
        icd_chapter,
        week,
        count(distinct note_id)    as weekly_note_count,
        count(distinct patient_id) as weekly_patient_count
    from base
    group by 1, 2, 3, 4
),

totals as (
    select
        icd_code,
        count(distinct note_id)    as total_notes,
        count(distinct patient_id) as total_patients
    from base
    group by 1
),

with_wow as (
    select
        w.icd_code,
        w.description,
        w.icd_chapter,
        w.week,
        w.weekly_note_count,
        w.weekly_patient_count,
        t.total_notes,
        t.total_patients,
        lag(w.weekly_note_count) over (
            partition by w.icd_code
            order by w.week asc
        ) as prev_week_note_count
    from weekly w
    join totals t on w.icd_code = t.icd_code
)

select
    icd_code,
    description,
    icd_chapter,
    week::date                                                          as week,
    weekly_note_count,
    weekly_patient_count,
    total_notes,
    total_patients,
    case
        when prev_week_note_count is null or prev_week_note_count = 0 then null
        else round(
            (weekly_note_count - prev_week_note_count) * 100.0 / prev_week_note_count,
            2
        )
    end as wow_pct_change
from with_wow
