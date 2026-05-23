{{ config(materialized='table') }}

with base as (
    select
        medication_name,
        dosage,
        frequency,
        note_id,
        patient_id
    from {{ ref('stg_medications') }}
),

agg as (
    select
        medication_name,
        count(distinct patient_id) as patient_count,
        count(distinct note_id)    as note_count
    from base
    group by 1
),

dosage_ranked as (
    select
        medication_name,
        dosage,
        count(*) as dosage_freq,
        row_number() over (
            partition by medication_name
            order by count(*) desc
        ) as rn
    from base
    where dosage is not null
    group by 1, 2
),

freq_ranked as (
    select
        medication_name,
        frequency,
        count(*) as freq_count,
        row_number() over (
            partition by medication_name
            order by count(*) desc
        ) as rn
    from base
    where frequency is not null
    group by 1, 2
),

icd_conf as (
    select
        m.medication_name,
        avg(i.confidence) as avg_confidence
    from {{ ref('stg_medications') }} m
    join {{ ref('stg_icd_codes') }} i on m.note_id = i.note_id
    group by 1
)

select
    a.medication_name,
    a.patient_count,
    a.note_count,
    coalesce(c.avg_confidence, 0.0)  as avg_confidence,
    d.dosage                          as most_common_dosage,
    f.frequency                       as most_common_frequency
from agg a
left join icd_conf c     on a.medication_name = c.medication_name
left join dosage_ranked d on a.medication_name = d.medication_name and d.rn = 1
left join freq_ranked f   on a.medication_name = f.medication_name and f.rn = 1
order by a.patient_count desc
