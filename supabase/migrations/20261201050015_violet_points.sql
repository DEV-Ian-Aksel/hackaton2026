create table public.violet_points (
  id bigint generated always as identity primary key,
  name text not null check (char_length(btrim(name)) between 1 and 160),
  address text not null check (char_length(btrim(address)) between 1 and 220),
  hours text not null default '' check (char_length(hours) <= 160),
  published boolean not null default false
);
alter table public.violet_points enable row level security;
revoke all on public.violet_points from anon, authenticated;
grant select on public.violet_points to anon, authenticated;
grant insert, update on public.violet_points to authenticated;
grant usage on sequence public.violet_points_id_seq to authenticated;
create policy violet_points_read on public.violet_points for select
  to anon, authenticated using (published);
create policy violet_points_review on public.violet_points for select
  to authenticated using ((select saferise_private.is_global_admin()));
create policy violet_points_add on public.violet_points for insert
  to authenticated with check ((select saferise_private.is_global_admin()));
create policy violet_points_edit on public.violet_points for update
  to authenticated using ((select saferise_private.is_global_admin()))
  with check ((select saferise_private.is_global_admin()));
create trigger record_admin_event after insert or update on public.violet_points
  for each row execute function saferise_private.record_admin_event();
