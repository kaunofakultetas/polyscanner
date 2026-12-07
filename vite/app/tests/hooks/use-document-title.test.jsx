// -----------------------------------------------------------
//  [*] Tests — useDocumentTitle, the browser tab's title
//
//  "<page> · Polyscanner": the page's own name first, so open
//  tabs stay tellable apart. A title that is not known yet
//  (null, undefined, empty — the data still loading) leaves
//  the tab as it is; the title follows the page's as it
//  changes, and stays when the page closes, until the next
//  page names its own.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { renderHookInFrame } from '../support/a/frame';
import { QUESTION_OPEN } from '../support/backend/fixtures';
import useDocumentTitle from '@/hooks/useDocumentTitle';







// -----------------------------------------------------------
// renderTitle
// -----------------------------------------------------------
//
// Mounts useDocumentTitle in the app's frame with a title;
// `rerender` takes the next title as a prop.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderTitle(title) {
  return renderHookInFrame((props) => useDocumentTitle(props.title), { initialProps: { title } });
}







// -----------------------------------------------------------
// The tab title
// -----------------------------------------------------------
//
// What the tab shows, and when it is left alone.
// -----------------------------------------------------------

describe('useDocumentTitle', () => {

  it('titles the tab "<page> · Polyscanner"', () => {
    renderTitle('Markets');

    expect(document.title).toBe('Markets · Polyscanner');
  });


  it('leaves the tab alone while the title is not known yet — null, undefined or empty', () => {
    document.title = 'Markets · Polyscanner';
    const { rerender } = renderTitle(null);
    expect(document.title).toBe('Markets · Polyscanner');

    rerender({ title: undefined });
    expect(document.title).toBe('Markets · Polyscanner');

    rerender({ title: '' });
    expect(document.title).toBe('Markets · Polyscanner');
  });


  it('follows the title once the data arrives, and keeps it when the title goes unknown again', () => {
    const { rerender } = renderTitle(null);
    expect(document.title).toBe('');

    rerender({ title: QUESTION_OPEN });
    expect(document.title).toBe(`${QUESTION_OPEN} · Polyscanner`);

    rerender({ title: 'Leaderboard' });
    expect(document.title).toBe('Leaderboard · Polyscanner');

    rerender({ title: null });
    expect(document.title).toBe('Leaderboard · Polyscanner');
  });


  it('stays when the page closes, until the next page names its own', () => {
    const { unmount } = renderTitle('System');
    unmount();
    expect(document.title).toBe('System · Polyscanner');

    renderTitle('Overview');
    expect(document.title).toBe('Overview · Polyscanner');
  });
});
