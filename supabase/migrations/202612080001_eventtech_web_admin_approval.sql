create or replace function public.eventtech_web_approve_user_as_admin(p_user_id uuid)
returns void
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
    if not public.eventtech_web_is_admin() then
        raise exception 'Administrator access required' using errcode = '42501';
    end if;
    if p_user_id = auth.uid() then
        raise exception 'Administrators cannot change their own role' using errcode = '42501';
    end if;

    update public.eventtech_web_profiles
    set status = 'approved',
        role = 'admin'
    where user_id = p_user_id
      and role = 'user'
      and status = 'pending';

    if not found then
        raise exception 'Pending user not found';
    end if;
end;
$$;

revoke all on function public.eventtech_web_approve_user_as_admin(uuid) from public, anon, authenticated;
grant execute on function public.eventtech_web_approve_user_as_admin(uuid) to authenticated;
