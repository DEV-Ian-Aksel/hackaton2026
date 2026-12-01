create table public.user_saved_resources (
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  resource_id bigint not null references public.resources(id) on delete cascade,
  saved_at timestamptz not null default now(),
  primary key (user_id, resource_id)
);

create table public.user_completed_routes (
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  route_id bigint not null references public.routes(id) on delete cascade,
  completed_at timestamptz not null default now(),
  primary key (user_id, route_id)
);

create index on public.user_saved_resources (resource_id);
create index on public.user_completed_routes (route_id);

alter table public.user_saved_resources enable row level security;
alter table public.user_completed_routes enable row level security;

revoke all on public.user_saved_resources, public.user_completed_routes from anon, authenticated;
grant select, delete on public.user_saved_resources, public.user_completed_routes to authenticated;
grant insert (resource_id) on public.user_saved_resources to authenticated;
grant insert (route_id) on public.user_completed_routes to authenticated;

create policy saved_resources_read on public.user_saved_resources
  for select to authenticated using (user_id = (select auth.uid()));
create policy saved_resources_remove on public.user_saved_resources
  for delete to authenticated using (user_id = (select auth.uid()));
create policy saved_resources_add on public.user_saved_resources
  for insert to authenticated with check (
    user_id = (select auth.uid()) and exists (
      select 1 from public.resources where id = resource_id and published
    )
  );

create policy completed_routes_read on public.user_completed_routes
  for select to authenticated using (user_id = (select auth.uid()));
create policy completed_routes_remove on public.user_completed_routes
  for delete to authenticated using (user_id = (select auth.uid()));
create policy completed_routes_add on public.user_completed_routes
  for insert to authenticated with check (
    user_id = (select auth.uid()) and exists (
      select 1 from public.routes where id = route_id and published
    )
  );
