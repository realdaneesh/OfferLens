-- Run with the Supabase CLI against your own project. All history is user-owned.
create table public.profiles (
  user_id uuid primary key references auth.users(id) on delete cascade,
  display_name text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table public.saved_analyses (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  title text not null check (char_length(title) between 1 and 200),
  data jsonb not null check (jsonb_typeof(data) = 'object' and octet_length(data::text) <= 250000),
  evidence_included boolean not null default false,
  created_at timestamptz not null default now()
);

create table public.saved_comparisons (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  title text not null check (char_length(title) between 1 and 200),
  data jsonb not null check (jsonb_typeof(data) = 'object' and octet_length(data::text) <= 750000),
  evidence_included boolean not null default false,
  created_at timestamptz not null default now()
);

create table public.saved_company_checks (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  title text not null check (char_length(title) between 1 and 200),
  data jsonb not null check (jsonb_typeof(data) = 'object' and octet_length(data::text) <= 100000),
  created_at timestamptz not null default now()
);

create table public.user_preferences (
  user_id uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  comparison_priorities text[] not null default array['compensation']::text[]
    check (comparison_priorities <@ array['compensation','flexibility','notice']::text[]),
  updated_at timestamptz not null default now()
);

create index saved_analyses_owner_date on public.saved_analyses(user_id, created_at desc);
create index saved_comparisons_owner_date on public.saved_comparisons(user_id, created_at desc);
create index saved_company_checks_owner_date on public.saved_company_checks(user_id, created_at desc);

alter table public.profiles enable row level security;
alter table public.saved_analyses enable row level security;
alter table public.saved_comparisons enable row level security;
alter table public.saved_company_checks enable row level security;
alter table public.user_preferences enable row level security;

revoke all on public.profiles, public.saved_analyses, public.saved_comparisons,
  public.saved_company_checks, public.user_preferences from anon, authenticated;
grant select, insert, update, delete on public.profiles, public.user_preferences to authenticated;
grant select, insert, update, delete on public.saved_analyses, public.saved_comparisons,
  public.saved_company_checks to authenticated;

create policy "Own profile read" on public.profiles for select to authenticated using ((select auth.uid()) = user_id);
create policy "Own profile insert" on public.profiles for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "Own profile update" on public.profiles for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "Own profile delete" on public.profiles for delete to authenticated using ((select auth.uid()) = user_id);

create policy "Own analyses read" on public.saved_analyses for select to authenticated using ((select auth.uid()) = user_id);
create policy "Own analyses insert" on public.saved_analyses for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "Own analyses update" on public.saved_analyses for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "Own analyses delete" on public.saved_analyses for delete to authenticated using ((select auth.uid()) = user_id);
create policy "Own comparisons read" on public.saved_comparisons for select to authenticated using ((select auth.uid()) = user_id);
create policy "Own comparisons insert" on public.saved_comparisons for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "Own comparisons update" on public.saved_comparisons for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "Own comparisons delete" on public.saved_comparisons for delete to authenticated using ((select auth.uid()) = user_id);
create policy "Own company checks read" on public.saved_company_checks for select to authenticated using ((select auth.uid()) = user_id);
create policy "Own company checks insert" on public.saved_company_checks for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "Own company checks update" on public.saved_company_checks for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "Own company checks delete" on public.saved_company_checks for delete to authenticated using ((select auth.uid()) = user_id);

create policy "Own preferences read" on public.user_preferences for select to authenticated using ((select auth.uid()) = user_id);
create policy "Own preferences insert" on public.user_preferences for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "Own preferences update" on public.user_preferences for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "Own preferences delete" on public.user_preferences for delete to authenticated using ((select auth.uid()) = user_id);

create function public.create_offerlens_account_rows()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (user_id) values (new.id) on conflict do nothing;
  insert into public.user_preferences (user_id) values (new.id) on conflict do nothing;
  return new;
end;
$$;

create trigger create_offerlens_account_rows
after insert on auth.users
for each row execute function public.create_offerlens_account_rows();

insert into public.profiles (user_id) select id from auth.users on conflict do nothing;
insert into public.user_preferences (user_id) select id from auth.users on conflict do nothing;
