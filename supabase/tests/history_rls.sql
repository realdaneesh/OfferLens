-- Run against a disposable local Supabase database as an admin role.
-- This transaction creates only synthetic users and rolls back all changes.
begin;
insert into auth.users (id, instance_id, aud, role, email, encrypted_password,
  email_confirmed_at, created_at, updated_at)
values
  ('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', '00000000-0000-0000-0000-000000000000',
   'authenticated', 'authenticated', 'a@phase8.example.invalid', '', now(), now(), now()),
  ('bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb', '00000000-0000-0000-0000-000000000000',
   'authenticated', 'authenticated', 'b@phase8.example.invalid', '', now(), now(), now());

set local role authenticated;
select set_config('request.jwt.claim.sub', 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', true);
insert into public.saved_analyses (id, title, data)
values ('cccccccc-cccc-4ccc-8ccc-cccccccccccc', 'Account A', '{}');
insert into public.saved_comparisons (id, title, data)
values ('dddddddd-dddd-4ddd-8ddd-dddddddddddd', 'A comparison', '{}');
insert into public.saved_company_checks (id, title, data)
values ('eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee', 'A company check', '{}');

select set_config('request.jwt.claim.sub', 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb', true);
do $$
begin
  if exists (select 1 from public.saved_analyses where id = 'cccccccc-cccc-4ccc-8ccc-cccccccccccc') then
    raise exception 'Account B read account A history';
  end if;
  if exists (select 1 from public.saved_comparisons where id = 'dddddddd-dddd-4ddd-8ddd-dddddddddddd')
    or exists (select 1 from public.saved_company_checks where id = 'eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee')
    or exists (select 1 from public.profiles where user_id = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa')
    or exists (select 1 from public.user_preferences where user_id = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa') then
    raise exception 'Account B read another account-owned table';
  end if;
  update public.saved_analyses set title = 'Changed by B' where id = 'cccccccc-cccc-4ccc-8ccc-cccccccccccc';
  delete from public.saved_analyses where id = 'cccccccc-cccc-4ccc-8ccc-cccccccccccc';
  update public.saved_comparisons set title = 'Changed by B' where id = 'dddddddd-dddd-4ddd-8ddd-dddddddddddd';
  delete from public.saved_company_checks where id = 'eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee';
  begin
    insert into public.saved_analyses (user_id, title, data)
    values ('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', 'Impersonation', '{}');
    raise exception 'Account B inserted an account A row';
  exception when check_violation or insufficient_privilege then null;
  end;
end $$;

select set_config('request.jwt.claim.sub', 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', true);
do $$
begin
  if not exists (select 1 from public.saved_analyses where id = 'cccccccc-cccc-4ccc-8ccc-cccccccccccc' and title = 'Account A') then
    raise exception 'Account A row was modified or removed by B';
  end if;
  if not exists (select 1 from public.saved_comparisons where id = 'dddddddd-dddd-4ddd-8ddd-dddddddddddd' and title = 'A comparison')
    or not exists (select 1 from public.saved_company_checks where id = 'eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee') then
    raise exception 'Account B modified another saved row';
  end if;
end $$;
delete from public.saved_analyses where id = 'cccccccc-cccc-4ccc-8ccc-cccccccccccc';
do $$
begin
  if exists (select 1 from public.saved_analyses where id = 'cccccccc-cccc-4ccc-8ccc-cccccccccccc') then
    raise exception 'Account A could not delete own row';
  end if;
end $$;

select set_config('request.jwt.claim.sub', '', true);
do $$
begin
  if exists (select 1 from public.saved_analyses)
    or exists (select 1 from public.saved_comparisons)
    or exists (select 1 from public.saved_company_checks)
    or exists (select 1 from public.profiles)
    or exists (select 1 from public.user_preferences) then
    raise exception 'Anonymous request read saved history';
  end if;
end $$;
rollback;
