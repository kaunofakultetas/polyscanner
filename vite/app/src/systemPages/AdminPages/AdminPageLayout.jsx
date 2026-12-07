// -----------------------------------------------------------
//  [*] Admin — AdminPageLayout
//
//  The shared frame of every signed-in page: the burgundy
//  navigation spine down the left edge, the white top bar
//  across the rest, and the page content in a scrollable
//  area under the bar, on the mist canvas, capped at
//  1480 px and centered on very wide screens. Below the `md`
//  breakpoint the spine gives its width back to the page and
//  the bar's menu button opens the same links as a drawer.
//  Also mounts the react-hot-toast <Toaster> the control
//  actions and copy buttons report through.
//
//  The frame is a CSS grid so the landmarks keep their
//  reading order in the document — the bar, the navigation,
//  then the content — while the spine is drawn full height
//  beside both.
//
//  Every page wraps itself in this layout (the house
//  pattern), so the navbar and sidebar remount per page —
//  both keep what must survive that in module-level state.
//
//  Used by:
//    - every AdminPages/* page
// -----------------------------------------------------------

import { Toaster } from 'react-hot-toast';

import Navbar from '@/components/Navbar/Navbar';
import Sidebar from '@/components/Admin/Sidebar/Sidebar';


// The toasts' look: the ink chip of the tooltips, a little
// lower than the bar
const TOAST_OPTIONS = {
  style: { fontSize: '14px', borderRadius: '10px', background: '#201B1E', color: '#ffffff', padding: '8px 12px' },
};







// -----------------------------------------------------------
// AdminPageLayout (default export)
// -----------------------------------------------------------
//
// Full-viewport grid: from `md` up two columns (the spine's
// own width, then the page) and two rows (the 60 px bar,
// then the content), the spine spanning both rows; below
// `md` one column, the spine hidden. Only the content area
// scrolls, so the bar and the spine stay put. The scroll
// area is positioned (relative) so it is the containing
// block of everything absolutely positioned inside the page
// — the DataTable's screen-reader caption above all. Without
// it such an element is placed against the window at its
// spot deep in a long page, escapes the scroll area and
// stretches the whole document: the window then scrolls on
// past the layout into blank space (thousands of pixels on
// the crypto up/down page).
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function AdminPageLayout({ children }) {
  return (
    <div className="h-screen grid grid-cols-1 grid-rows-[60px_minmax(0,1fr)] md:grid-cols-[auto_minmax(0,1fr)] bg-page">
      <div className="min-w-0 md:col-start-2 md:row-start-1">
        <Navbar />
      </div>
      <Toaster position="top-center" containerStyle={{ top: 72 }} toastOptions={TOAST_OPTIONS} />
      <div className="hidden md:block md:col-start-1 md:row-start-1 md:row-span-2 min-h-0">
        <Sidebar />
      </div>
      <main className="relative min-w-0 min-h-0 overflow-auto md:col-start-2 md:row-start-2">
        <div className="max-w-[1480px] mx-auto px-4 pt-5 pb-10 sm:px-6 lg:px-8 lg:pt-7">
          {children}
        </div>
      </main>
    </div>
  );
}
