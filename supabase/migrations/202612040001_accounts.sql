create schema seneca_private;
revoke all on schema seneca_private from public, anon, authenticated;

create table seneca_private.account_state (
  user_id uuid primary key references auth.users on delete cascade,
  cursor bigint not null default 0,
  deleting boolean not null default false
);
create table seneca_private.receipts (
  user_id uuid references auth.users on delete cascade,
  operation_id uuid,
  result jsonb not null,
  primary key (user_id, operation_id)
);
alter table seneca_private.account_state enable row level security;
alter table seneca_private.receipts enable row level security;

create function seneca_private.live_session(recent boolean default false)
returns boolean language sql stable security definer set search_path = '' as $$
  select exists (
    select from auth.sessions s
    where s.id::text = (auth.jwt()->>'session_id') and s.user_id = auth.uid()
      and (not recent or s.created_at > now() - interval '10 minutes')
      and (s.not_after is null or s.not_after > now())
  ) and not exists (
    select from seneca_private.account_state where user_id = auth.uid() and deleting
  )
$$;

create table public.profiles (
  id uuid primary key,
  user_id uuid not null references auth.users on delete cascade,
  updated_at timestamptz not null,
  deleted_at timestamptz,
  version bigint not null check (version > 0),
  change_cursor bigint not null,
  data jsonb not null,
  check (id = user_id)
);

create table public.devices (
  like public.profiles including defaults including indexes,
  foreign key (user_id) references auth.users on delete cascade,
  check (version > 0)
);

create table public.settings (
  like public.profiles including defaults including indexes,
  foreign key (user_id) references auth.users on delete cascade,
  check (version > 0)
);
create unique index settings_owner_key on public.settings (user_id, (data->>'key'));

do $$
declare entity text;
begin
  foreach entity in array array['profiles','devices','settings'] loop
    execute format('alter table public.%I enable row level security', entity);
    execute format('revoke all on public.%I from public, anon, authenticated', entity);
    execute format('grant select on public.%I to authenticated', entity);
    execute format(
      'create policy read_own on public.%I for select to authenticated using
       (user_id = (select auth.uid()) and (select seneca_private.live_session()))', entity
    );
    execute format('create index on public.%I (user_id, change_cursor)', entity);
  end loop;
end
$$;

create function public.seneca_write(
  entity text, record_id uuid, operation_id uuid, payload jsonb, tombstone boolean default false
) returns jsonb language plpgsql security definer set search_path = '' as $$
declare
  owner uuid := auth.uid();
  next_cursor bigint;
  result jsonb;
  stamp timestamptz;
begin
  if owner is null then raise exception 'Sign-in required' using errcode = '42501'; end if;
  perform pg_advisory_xact_lock(hashtextextended(owner::text, 0));
  if not seneca_private.live_session() then
    raise exception 'Session ended' using errcode = '42501';
  end if;
  if record_id is null or operation_id is null or tombstone is null
     or coalesce(jsonb_typeof(payload), '') <> 'object' or octet_length(payload::text) > 1024 then
    raise exception 'Invalid record' using errcode = '22023';
  end if;
  case entity
    when 'profiles' then
      if record_id <> owner or payload - 'display_name' <> '{}' or
         coalesce(jsonb_typeof(payload->'display_name'), 'string') <> 'string' then
        raise exception 'Invalid profile' using errcode = '22023';
      end if;
    when 'devices' then
      if payload - array['label','platform'] <> '{}' or
         coalesce(jsonb_typeof(payload->'label'), '') <> 'string' or
         coalesce(payload->>'platform','') not in ('win32','darwin','linux') then
        raise exception 'Invalid device' using errcode = '22023';
      end if;
    when 'settings' then
      if payload - array['key','value'] <> '{}' or
         coalesce(payload->>'key','') <> 'interface_scale' or
         coalesce(jsonb_typeof(payload->'value'),'') <> 'number' or
         coalesce(payload->>'value','') !~ '^(9[0-9]|1[0-4][0-9]|150)$' or
         record_id <> md5(owner::text || ':interface_scale')::uuid then
        raise exception 'Invalid setting' using errcode = '22023';
      end if;
    else
      raise exception 'Unknown entity' using errcode = '22023';
  end case;

  select r.result into result from seneca_private.receipts r
    where r.user_id = owner and r.operation_id = seneca_write.operation_id;
  if found then return result; end if;

  insert into seneca_private.account_state as state (user_id, cursor) values (owner, 1)
  on conflict (user_id) do update set cursor = state.cursor + 1
  returning cursor into next_cursor;
  stamp := clock_timestamp();
  execute format(
    'insert into public.%I as rec (id,user_id,updated_at,deleted_at,version,change_cursor,data)
     values ($1,$2,$3,case when $4 then $3 end,1,$5,$6)
     on conflict (id) do update set updated_at=excluded.updated_at, deleted_at=excluded.deleted_at,
      version=rec.version+1, change_cursor=excluded.change_cursor, data=excluded.data
     where rec.user_id=excluded.user_id returning to_jsonb(rec)', entity
  ) into result using record_id, owner, stamp, tombstone, next_cursor, payload;
  if result is null then raise exception 'Record unavailable' using errcode = '42501'; end if;

  insert into seneca_private.receipts values (owner, operation_id, result);
  return result;
end
$$;

create function public.seneca_pull(after_cursor bigint default 0, through_cursor bigint default null)
returns jsonb language plpgsql stable security definer set search_path = '' as $$
declare owner uuid := auth.uid();
declare watermark bigint;
begin
  if not seneca_private.live_session() then
    raise exception 'Session ended' using errcode = '42501';
  end if;
  select least(coalesce(through_cursor, cursor), cursor) into watermark
    from seneca_private.account_state where user_id=owner;
  return jsonb_build_object('watermark',coalesce(watermark,0), 'rows',coalesce((
    select jsonb_agg(row order by seq) from (
      select * from (
        select change_cursor as seq, to_jsonb(p) || '{"entity":"profiles"}'::jsonb as row from public.profiles p where user_id=owner
        union all
        select change_cursor, to_jsonb(d) || '{"entity":"devices"}'::jsonb from public.devices d where user_id=owner
        union all
        select change_cursor, to_jsonb(s) || '{"entity":"settings"}'::jsonb from public.settings s where user_id=owner
      ) feed where seq>after_cursor and seq<=watermark order by seq limit 100
    ) page
  ),'[]'::jsonb));
end
$$;

create function public.seneca_account(action text) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare owner uuid := auth.uid();
begin
  if owner is null then raise exception 'Sign-in required' using errcode = '42501'; end if;
  perform pg_advisory_xact_lock(hashtextextended(owner::text, 0));
  if not seneca_private.live_session(action in ('delete','export','password')) then
    raise exception 'Sign in again to continue' using errcode = '42501';
  end if;
  case action
    when 'export' then
      return jsonb_build_object('schema_version',1,'account',(
        select jsonb_build_object('id',id,'email',email,'created_at',created_at) from auth.users where id=owner
      ),
      'profiles',coalesce((select jsonb_agg(p) from public.profiles p where user_id=owner),'[]'),
      'devices',coalesce((select jsonb_agg(d) from public.devices d where user_id=owner),'[]'),
      'settings',coalesce((select jsonb_agg(s) from public.settings s where user_id=owner),'[]'));
    when 'password' then return '{}'::jsonb;
    when 'delete' then
      insert into seneca_private.account_state (user_id,deleting) values (owner,true)
        on conflict (user_id) do update set deleting=true;
      delete from auth.sessions where user_id=owner;
      return '{}'::jsonb;
    when 'logout' then
      delete from auth.sessions where user_id=owner;
      return '{}'::jsonb;
    else raise exception 'Invalid account action' using errcode = '22023';
  end case;
end
$$;

revoke execute on function public.seneca_write(text,uuid,uuid,jsonb,boolean),
  public.seneca_pull(bigint,bigint), public.seneca_account(text) from public, anon;
grant execute on function public.seneca_write(text,uuid,uuid,jsonb,boolean),
  public.seneca_pull(bigint,bigint), public.seneca_account(text) to authenticated;

create function public.seneca_deletion_queue()
returns table (user_id uuid)
language sql stable security definer set search_path = '' as $$
  select user_id from seneca_private.account_state where deleting order by user_id limit 25
$$;

create function public.seneca_deletion_objects(target uuid)
returns table (bucket_id text, name text)
language sql stable security definer set search_path = '' as $$
  select bucket_id, name from storage.objects
   where owner_id = target::text and exists (
     select from seneca_private.account_state where user_id=target and deleting
   )
   order by bucket_id, name limit 100
$$;

revoke execute on function public.seneca_deletion_queue(), public.seneca_deletion_objects(uuid)
  from public, anon, authenticated;
grant execute on function public.seneca_deletion_queue(), public.seneca_deletion_objects(uuid)
  to service_role;
