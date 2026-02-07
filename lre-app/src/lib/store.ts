import { load } from "@tauri-apps/plugin-store";

const STORE_PATH = "settings.json";

export async function saveSetting(key: string, value: any) {
    const store = await load(STORE_PATH);
    await store.set(key, value);
    await store.save();
}

export async function getSetting<T>(key: string, defaultValue: T): Promise<T> {
    const store = await load(STORE_PATH);
    const value = await store.get<T>(key);
    return value !== undefined ? value : defaultValue;
}

export async function getAllSettings() {
    const store = await load(STORE_PATH);
    return await store.entries();
}
