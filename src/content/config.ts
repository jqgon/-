import { defineCollection, z } from 'astro:content';

const briefItem = z.object({
  headline: z.string(),
  comment: z.string().default(''),
  url: z.string().url().or(z.string()),
  source: z.string().default(''),
  importance: z.number().min(1).max(5).default(3),
});

const highlight = z.object({
  title: z.string(),
  summary: z.string().default(''),
  url: z.string().url().or(z.string()),
  source: z.string().default(''),
  category: z.string().default(''),
  importance: z.number().min(1).max(5).default(4),
});

const dateLike = z
  .union([z.string(), z.date()])
  .transform((v) => (v instanceof Date ? v.toISOString().slice(0, 10) : v))
  .optional();

const industryEvent = z.object({
  title: z.string(),
  description: z.string().default(''),
  url: z.string().url().or(z.string()).optional(),
  category: z.string().default(''),
  date: dateLike,
});

const categoryBlock = z.object({
  items: z.array(briefItem).default([]),
  observation: z.string().default(''),
});

const briefs = defineCollection({
  type: 'content',
  schema: z.object({
    date: z.coerce.date(),
    title: z.string(),
    greeting: z.string().default(''),
    highlights: z.array(highlight).default([]),
    categories: z.record(z.string(), categoryBlock).default({}),
    industry_events: z.array(industryEvent).default([]),
    tags: z.array(z.string()).default([]),
    article_count: z.number().default(0),
  }),
});

export const collections = { briefs };
