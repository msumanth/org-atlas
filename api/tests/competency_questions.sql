-- Competency questions: what the Org Atlas graph has to be able to answer.
-- 1 to 12 are about the flow of work. 13 to 18 came with phase 8: what a task needs and
-- produces, who signs it off and up to what amount, what waits for a sign-off, how old a
-- fact is, and who answers for a task.
--
-- Run against the sample:  psql -h localhost -p 5433 -U orgatlas -d orgatlas -f api/tests/competency_questions.sql
-- tests/test_phase8_done.py runs every one of them, and checks the answers to 13 to 18.

\echo 'CQ1  What are the steps of the process, in order, and who does each?'
with recursive lvl(id, depth) as (
  select n.id, 0 from nodes n where n.type='task'
    and not exists (select 1 from edges e where e.type='hands_off_to' and e.dst=n.id and e.status<>'disputed')
  union
  select e.dst, l.depth+1 from lvl l join edges e on e.src=l.id and e.type='hands_off_to' and e.status<>'disputed'
  where l.depth < 20
)
select max(l.depth) as step, t.name as task, r.name as role, t.props->>'system' as system
from lvl l join nodes t on t.id=l.id
left join edges p on p.type='performs' and p.dst=t.id left join nodes r on r.id=p.src
group by t.name, r.name, t.props->>'system' order by 1, 2;

\echo 'CQ2  Which role performs "Match invoice to PO", and how many people hold it?'
select r.name as role, r.props->>'people' as people, r.props->>'department' as department
from edges e join nodes r on r.id=e.src where e.type='performs' and e.dst='task:match-invoice-to-po';

\echo 'CQ3  Which systems does each task run in?'
select t.name as task, s.name as system from edges e join nodes t on t.id=e.src join nodes s on s.id=e.dst
where e.type='uses' order by 2, 1;

\echo 'CQ4  What is downstream of "Match invoice to PO" (blast radius)?'
with recursive down(id, hops) as (
  select e.dst, 1 from edges e where e.type='hands_off_to' and e.src='task:match-invoice-to-po' and e.status<>'disputed'
  union
  select e.dst, d.hops+1 from down d join edges e on e.src=d.id and e.type='hands_off_to' and e.status<>'disputed' where d.hops < 20
)
select min(d.hops) as hops, t.name as task, r.name as role, r.props->>'department' as department
from down d join nodes t on t.id=d.id
left join edges p on p.type='performs' and p.dst=t.id left join nodes r on r.id=p.src
group by t.name, r.name, r.props->>'department' order by 1;

\echo 'CQ5  Which handoffs are agreed, one-sided or disputed, and on what evidence?'
select a.name as from_task, b.name as to_task, e.status, e.source, e.reported_by, e.confirmed_by, e.props->>'cases' as cases_in_log
from edges e join nodes a on a.id=e.src join nodes b on b.id=e.dst where e.type='hands_off_to' order by e.status, 1;

\echo 'CQ6  How often does each task run, how long does it take, and what does the time rest on?'
select name as task, props->>'runs_per_month' as runs_per_month,
  coalesce(props->>'logged_minutes', props->>'minutes_per_run') as minutes,
  case when props ? 'logged_minutes' then 'log' when props ? 'timed_samples' then 'timer + stated'
       when props ? 'minutes_per_run' then 'stated only' else 'unknown' end as time_evidence
from nodes where type='task' order by (props->>'runs_per_month')::float desc nulls last;

\echo 'CQ7  Which tasks happen outside any logged system?'
select name as task, props->>'system' as system, props->>'origin' as known_from from nodes
where type='task' and (props->>'outside_system')::boolean is true;

\echo 'CQ8  What does each role cost, and how many hours a month does its work take?'
select r.name as role, r.props->>'hourly_rate' as hourly_rate, r.props->>'people' as people,
  round(sum((t.props->>'runs_per_month')::numeric * coalesce(t.props->>'logged_minutes', t.props->>'minutes_per_run')::numeric / 60), 1) as hours_per_month
from nodes r join edges e on e.type='performs' and e.src=r.id join nodes t on t.id=e.dst
where r.type='role' group by 1,2,3 order by 4 desc nulls last;

\echo 'CQ9  Which tasks follow explicit rules, need no judgment and need no sign-off?'
select name as task, props->>'explicit_rules' as explicit_rules, props->>'needs_judgment' as needs_judgment,
  props->>'sign_off_required' as sign_off, props->>'structured_inputs' as structured_inputs, props->>'error_tolerant' as error_tolerant
from nodes where type='task' order by 1;

\echo 'CQ10 Where does work fail or get redone, and why?'
select name as task, props->>'rework_rate_record' as rework_in_log, props->>'exception_rate_reported' as people_reporting_failures,
  props->'exception_causes' as causes
from nodes where type='task' and (coalesce((props->>'rework_rate_record')::float,0) > 0 or coalesce((props->>'exception_rate_reported')::float,0) > 0);

\echo 'CQ11 Which tasks depend on a single person?'
select t.name as task, r.name as role from nodes t join edges e on e.type='performs' and e.dst=t.id join nodes r on r.id=e.src
where (r.props->>'people')::int = 1 order by 2, 1;

\echo 'CQ12 Which handoffs cross a department boundary?'
select a.name as from_task, a.props->>'department' as from_dept, b.name as to_task, b.props->>'department' as to_dept, e.status
from edges e join nodes a on a.id=e.src join nodes b on b.id=e.dst
where e.type='hands_off_to' and a.props->>'department' <> b.props->>'department';

\echo 'CQ13 What must exist before each task can start?'
with alias as (
  select e.src as id, n.name as other from edges e join nodes n on n.id=e.dst
    where e.type='same_as' and e.status='confirmed' and n.type='artifact'
  union all
  select e.dst, n.name from edges e join nodes n on n.id=e.src
    where e.type='same_as' and e.status='confirmed' and n.type='artifact'
)
select t.name as task, a.name as thing,
  (select string_agg(other, ', ' order by other) from alias where alias.id=a.id) as also_called, e.status
from edges e join nodes t on t.id=e.src join nodes a on a.id=e.dst
where e.type='requires' order by 1, 2;

\echo 'CQ14 What does each task produce, and which task consumes it?'
-- Two names people agreed are one thing count as one. Chains of three or more names are not followed here.
with same(a, b) as (
  select id, id from nodes where type='artifact'
  union select e.src, e.dst from edges e join nodes n on n.id=e.src
    where e.type='same_as' and e.status='confirmed' and n.type='artifact'
  union select e.dst, e.src from edges e join nodes n on n.id=e.src
    where e.type='same_as' and e.status='confirmed' and n.type='artifact'
)
select p.name as producer, a.name as thing, c.name as consumer, pe.status as produces_status, re.status as requires_status
from edges pe join nodes p on p.id=pe.src join nodes a on a.id=pe.dst
join same s on s.a=pe.dst
join edges re on re.type='requires' and re.dst=s.b and re.src<>pe.src
join nodes c on c.id=re.src
where pe.type='produces' order by 1, 2, 3;

\echo 'CQ15 Who may approve a purchase order, and up to what limit?'
select r.name as role, e.status, (e.props->>'has_limit')::boolean as has_limit, (e.props->>'up_to')::numeric as up_to,
  e.props->>'limit_status' as limit_status, ab.name as signs_off_above
from nodes d join edges e on e.type='approves' and e.dst=d.id join nodes r on r.id=e.src
left join nodes ab on ab.id=e.props->>'above'
where d.type='decision' and d.props->>'task'='task:approve-purchase-order' and (d.props->>'active')::boolean
order by (e.props->>'above') is not null, r.name;

\echo 'CQ16 Which task waits on which sign-off?'
select w.name as task, t.name as waits_for_sign_off_on, e.status, coalesce((e.props->>'own')::boolean, false) as its_own
from edges e join nodes d on d.id=e.src join nodes w on w.id=e.dst join nodes t on t.id=d.props->>'task'
where e.type='gates' and (d.props->>'active')::boolean order by 1, 2;

\echo 'CQ17 When was each fact last agreed or said, and is it still current?'
-- An empty time means the fact was written before times were kept: unknown, not stale.
with said as (
  select e.*, coalesce(case when e.status='confirmed' then e.confirmed_at end, e.updated_at, e.created_at) as last_said
  from edges e
)
select s.type, a.name as from_name, b.name as to_name, s.status, s.last_said,
  coalesce(s.last_said < now() - make_interval(days => coalesce(
    (select (value->'v'->>'stale_after_days')::int from settings where key='assumptions'), 180)), false) as stale
from said s join nodes a on a.id=s.src join nodes b on b.id=s.dst
order by s.last_said nulls first, 1, 2, 3;

\echo 'CQ18 Who answers for each task, so who owns what is left of it after automation?'
select t.name as task, r.name as answers_for_it, e.status
from edges e join nodes r on r.id=e.src join nodes t on t.id=e.dst
where e.type='accountable_for' order by 1, 2;
