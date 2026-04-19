import { getCollection, type CollectionEntry } from 'astro:content';

export type Brief = CollectionEntry<'briefs'>;

export async function getAllBriefs(): Promise<Brief[]> {
  const briefs = await getCollection('briefs');
  return briefs.sort(
    (a, b) => b.data.date.getTime() - a.data.date.getTime(),
  );
}

export function briefSlug(b: Brief): string {
  const d = b.data.date;
  const yyyy = d.getUTCFullYear();
  const mm = String(d.getUTCMonth() + 1).padStart(2, '0');
  const dd = String(d.getUTCDate()).padStart(2, '0');
  return `${yyyy}-${mm}-${dd}`;
}

export function formatDate(d: Date): string {
  const yyyy = d.getUTCFullYear();
  const mm = String(d.getUTCMonth() + 1).padStart(2, '0');
  const dd = String(d.getUTCDate()).padStart(2, '0');
  return `${yyyy}-${mm}-${dd}`;
}

export function formatDateZh(d: Date): string {
  const yyyy = d.getUTCFullYear();
  const mm = d.getUTCMonth() + 1;
  const dd = d.getUTCDate();
  const weekdays = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
  return `${yyyy}年${mm}月${dd}日 · ${weekdays[d.getUTCDay()]}`;
}

export function isWithinDays(date: Date, days: number, now = new Date()): boolean {
  const cutoff = now.getTime() - days * 24 * 60 * 60 * 1000;
  return date.getTime() >= cutoff;
}

export function withinRange(briefs: Brief[], range: 'week' | 'month'): Brief[] {
  const days = range === 'week' ? 7 : 31;
  return briefs.filter((b) => isWithinDays(b.data.date, days));
}

export function collectHighlights(briefs: Brief[]) {
  return briefs
    .flatMap((b) =>
      b.data.highlights.map((h) => ({ ...h, briefDate: b.data.date, briefSlug: briefSlug(b) })),
    )
    .sort((a, b) => {
      if (b.importance !== a.importance) return b.importance - a.importance;
      return b.briefDate.getTime() - a.briefDate.getTime();
    });
}

export function collectByCategory(briefs: Brief[]) {
  const map = new Map<string, Array<{ brief: Brief; item: Brief['data']['categories'][string]['items'][number] }>>();
  for (const b of briefs) {
    for (const [cat, block] of Object.entries(b.data.categories)) {
      if (!map.has(cat)) map.set(cat, []);
      for (const item of block.items) {
        map.get(cat)!.push({ brief: b, item });
      }
    }
  }
  return map;
}

export function collectIndustryEvents(briefs: Brief[]) {
  return briefs
    .flatMap((b) =>
      b.data.industry_events.map((e) => ({ ...e, briefDate: b.data.date, briefSlug: briefSlug(b) })),
    )
    .sort((a, b) => b.briefDate.getTime() - a.briefDate.getTime());
}

export function collectTags(briefs: Brief[]): Array<{ tag: string; count: number }> {
  const counts = new Map<string, number>();
  for (const b of briefs) {
    for (const t of b.data.tags) {
      counts.set(t, (counts.get(t) || 0) + 1);
    }
  }
  return Array.from(counts.entries())
    .map(([tag, count]) => ({ tag, count }))
    .sort((a, b) => b.count - a.count);
}

export function groupByMonth(briefs: Brief[]) {
  const map = new Map<string, Brief[]>();
  for (const b of briefs) {
    const y = b.data.date.getUTCFullYear();
    const m = String(b.data.date.getUTCMonth() + 1).padStart(2, '0');
    const key = `${y}-${m}`;
    if (!map.has(key)) map.set(key, []);
    map.get(key)!.push(b);
  }
  return map;
}
