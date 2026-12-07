// -----------------------------------------------------------
//  [*] Test support (frame and building blocks) — a
//  ResizeObserver the test drives
//
//  setup.js installs an inert ResizeObserver: it observes and
//  never reports, which is all most components need. The
//  sidebar sizes its expanded panel from what its observer
//  reports about the invisible copy of the labels, so its
//  tests swap in this double (vi.stubGlobal — undone by
//  setup.js after the test) and report a label width
//  themselves, the way a browser does once the labels are
//  laid out or the web font arrives.
//
//  Used by:
//    - components/admin/sidebar.test.jsx — the content-fit
//      width
// -----------------------------------------------------------

import { vi } from 'vitest';
import { act } from '@testing-library/react';







// -----------------------------------------------------------
// installResizeObserverDouble
// -----------------------------------------------------------
//
// Replaces the global ResizeObserver with a recording double
// and hands back its controls: `observers` lists every
// observer created since (each with the elements it still
// watches and whether it was disconnected), `report` sends a
// content width to every element a live observer watches,
// inside act, as one entry per element.
//
// Used by:
//   - the sidebar's width tests
// -----------------------------------------------------------

export function installResizeObserverDouble() {

  const observers = [];

  class ResizeObserverDouble {
    constructor(callback) {
      this.callback = callback;
      this.targets = [];
      this.disconnected = false;
      observers.push(this);
    }

    observe(target) {
      this.targets.push(target);
    }

    unobserve(target) {
      this.targets = this.targets.filter((watched) => watched !== target);
    }

    disconnect() {
      this.disconnected = true;
      this.targets = [];
    }
  }

  vi.stubGlobal('ResizeObserver', ResizeObserverDouble);


  const report = (width) => act(() => {
    for (const observer of observers.filter((candidate) => !candidate.disconnected)) {
      for (const target of observer.targets) {
        observer.callback([{ target, contentRect: { width, height: 0 } }], observer);
      }
    }
  });

  return { observers, report };
}
