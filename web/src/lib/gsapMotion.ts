"use client";

import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

let pluginRegistered = false;

export function ensureGsapPlugins(): void {
  if (typeof window === "undefined" || pluginRegistered) return;
  gsap.registerPlugin(ScrollTrigger);
  pluginRegistered = true;
}

export function prefersReducedMotion(): boolean {
  if (typeof window === "undefined") return true;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export const MOTION = {
  ease: "power3.out",
  softEase: "expo.out",
  durationHeader: 0.9,
  durationSection: 0.85,
  durationCard: 0.78,
  durationModal: 0.54,
  durationAccordion: 0.5,
  staggerEach: 0.075,
  staggerMaxAmount: 0.42,
} as const;

function normalizeScopedSelector(selector: string): string {
  return selector
    .split(",")
    .map((part) => {
      const trimmed = part.trim();
      return trimmed.startsWith(">") ? `:scope ${trimmed}` : trimmed;
    })
    .filter(Boolean)
    .join(", ");
}

function safeQueryAll(container: HTMLElement, selector: string): HTMLElement[] {
  try {
    const normalized = normalizeScopedSelector(selector);
    if (!normalized) return [];
    return Array.from(container.querySelectorAll<HTMLElement>(normalized));
  } catch {
    return [];
  }
}

/**
 * Smoothly animates sections and marked cards inside a container.
 * Elements already visible in the viewport cascade immediately; elements
 * below the fold reveal smoothly via ScrollTrigger when scrolled into view.
 */
export function animateStageCascade(
  container: HTMLElement | null,
  selector = "section, [data-gsap='reveal'], [data-gsap='card']"
): gsap.Context | null {
  if (!container || prefersReducedMotion()) return null;
  ensureGsapPlugins();

  return gsap.context(() => {
    const rawTargets = safeQueryAll(container, selector);
    // Avoid double-animating nested children if their parent is already in the list
    const targets = rawTargets.filter(
      (el) => !rawTargets.some((other) => other !== el && other.contains(el))
    );

    if (targets.length === 0) {
      gsap.fromTo(
        container,
        { opacity: 0, y: 18 },
        {
          opacity: 1,
          y: 0,
          duration: MOTION.durationSection,
          ease: MOTION.ease,
          clearProps: "transform,opacity",
        }
      );
      return;
    }

    const foldThreshold = window.innerHeight * 0.95;
    const aboveFold: HTMLElement[] = [];
    const belowFold: HTMLElement[] = [];

    for (const el of targets) {
      const rect = el.getBoundingClientRect();
      if (rect.top <= foldThreshold) {
        aboveFold.push(el);
      } else {
        belowFold.push(el);
      }
    }

    if (aboveFold.length > 0) {
      gsap.fromTo(
        aboveFold,
        { opacity: 0, y: 20 },
        {
          opacity: 1,
          y: 0,
          duration: MOTION.durationSection,
          stagger:
            aboveFold.length > 5
              ? { amount: MOTION.staggerMaxAmount, from: "start" }
              : MOTION.staggerEach,
          ease: MOTION.ease,
          clearProps: "transform,opacity",
        }
      );
    }

    for (const el of belowFold) {
      gsap.fromTo(
        el,
        { opacity: 0, y: 26 },
        {
          opacity: 1,
          y: 0,
          duration: MOTION.durationSection,
          ease: MOTION.ease,
          clearProps: "transform,opacity",
          scrollTrigger: {
            trigger: el,
            start: "top 90%",
            once: true,
          },
        }
      );
    }

    ScrollTrigger.refresh();
  }, container);
}

/**
 * Smoothly cascades dynamically rendered cards/items (e.g. after an API response
 * or scenario run) without jarring speed.
 */
export function animateDynamicItems(
  container: HTMLElement | null,
  selector = "[data-gsap='item'], [data-gsap='card']"
): gsap.Context | null {
  if (!container || prefersReducedMotion()) return null;
  ensureGsapPlugins();

  return gsap.context(() => {
    const items = safeQueryAll(container, selector);
    if (items.length === 0) {
      gsap.fromTo(
        container,
        { opacity: 0, y: 16 },
        {
          opacity: 1,
          y: 0,
          duration: MOTION.durationCard,
          ease: MOTION.ease,
          clearProps: "transform,opacity",
        }
      );
      return;
    }

    gsap.fromTo(
      items,
      { opacity: 0, y: 18 },
      {
        opacity: 1,
        y: 0,
        duration: MOTION.durationCard,
        stagger:
          items.length > 5
            ? { amount: MOTION.staggerMaxAmount, from: "start" }
            : MOTION.staggerEach,
        ease: MOTION.ease,
        clearProps: "transform,opacity",
      }
    );
  }, container);
}

