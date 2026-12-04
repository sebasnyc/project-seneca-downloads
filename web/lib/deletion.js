import 'server-only';
import { createClient } from '@supabase/supabase-js';

function admin() {
  return createClient(process.env.SENECA_SUPABASE_URL, process.env.SUPABASE_SERVICE_ROLE_KEY, {
    auth: { persistSession: false, autoRefreshToken: false },
  });
}

export async function processDeletion(id) {
  const client = admin();
  for (let page = 0; page < 5; page++) {
    const { data, error } = await client.rpc('seneca_deletion_objects', { target: id });
    if (error) throw new Error('Could not list account files');
    if (data.length === 0) {
      const { error: deleteError } = await client.auth.admin.deleteUser(id, false);
      if (deleteError && deleteError.status !== 404) throw new Error('Could not delete account');
      return true;
    }
    const buckets = Map.groupBy(data, ({ bucket_id }) => bucket_id);
    for (const [bucket, files] of buckets) {
      const { error: removeError } = await client.storage.from(bucket).remove(files.map(({ name }) => name));
      if (removeError) throw new Error('Could not delete account files');
    }
  }
  return false;
}

export async function runDeletionQueue() {
  const { data, error } = await admin().rpc('seneca_deletion_queue');
  if (error) throw new Error('Could not load deletion queue');
  let pending = 0;
  for (const { user_id } of data) {
    try {
      if (!await processDeletion(user_id)) pending++;
    } catch {
      pending++;
    }
  }
  return pending;
}
