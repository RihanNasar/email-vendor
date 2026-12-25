import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

const merge = extendTailwindMerge({ extend: { classGroups: { "font-size": [{ text: ["xs", "sm", "base", "md", "lg", "xl", "2xl", "3xl", "4xl"] }] } } });

export const cn = (...inputs: ClassValue[]) => merge(clsx(inputs));
