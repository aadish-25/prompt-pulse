import { useCallback, useEffect, useMemo, useState } from 'react';
import { apiDeleteKey, apiListKeys, apiSaveKey, getByokKeys, setProviderKeys } from '../services/api';

/**
 * The signed-in user's own provider keys.
 *
 * When the server can store keys (ENCRYPTION_SECRET set), they are saved to the
 * account, encrypted, and the browser only learns which providers have one and
 * their last 4 characters. Otherwise keys live in this tab's memory, as before.
 *
 * `byokKeys` maps provider -> truthy, which is all the engine rules need.
 */
export function useAccountKeys(enabled = true) {
  const [saved, setSaved] = useState({ loaded: false, storage_enabled: false, keys: [] });
  const [memoryKeys, setMemoryKeys] = useState(getByokKeys);

  const reload = useCallback(async () => {
    try {
      const data = await apiListKeys();
      setSaved({ loaded: true, storage_enabled: Boolean(data.storage_enabled), keys: data.keys || [] });
    } catch {
      setSaved((s) => ({ ...s, loaded: true }));
    }
  }, []);

  useEffect(() => {
    if (enabled) reload();
  }, [enabled, reload]);

  const byokKeys = useMemo(
    () => (saved.storage_enabled ? Object.fromEntries(saved.keys.map((k) => [k.provider, true])) : memoryKeys),
    [saved, memoryKeys]
  );

  const saveKey = useCallback(
    async (provider, key) => {
      await apiSaveKey(provider, key);
      await reload();
    },
    [reload]
  );

  const removeKey = useCallback(
    async (provider) => {
      await apiDeleteKey(provider);
      await reload();
    },
    [reload]
  );

  const applyMemoryKeys = useCallback((keys) => {
    setProviderKeys(keys);
    setMemoryKeys(getByokKeys());
  }, []);

  return { byokKeys, storageEnabled: saved.storage_enabled, savedKeys: saved.keys, loaded: saved.loaded, saveKey, removeKey, applyMemoryKeys };
}
