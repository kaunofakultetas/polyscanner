// -----------------------------------------------------------
//  [*] Admin — NotFound
//
//  The catch-all for unknown paths of the signed-in app: an
//  EmptyState inside the normal layout (so the sidebar still
//  offers the way on) and a button back to the overview.
//
//  Used by:
//    - App.jsx — route *
// -----------------------------------------------------------

import { Link } from 'react-router-dom';
import { Button } from '@mui/material';
import WrongLocationOutlinedIcon from '@mui/icons-material/WrongLocationOutlined';

import AdminPageLayout from '@/systemPages/AdminPages/AdminPageLayout';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import PageTitle from '@/components/Other/PageTitle/PageTitle';







// -----------------------------------------------------------
// NotFound (default export)
// -----------------------------------------------------------
//
// Heading + explanation card.
//
// Used by:
//   - App.jsx — route *
// -----------------------------------------------------------

export default function NotFound() {
  return (
    <AdminPageLayout>
      <PageTitle title="Page not found" />
      <div className="bg-white rounded-[12px] border border-rule">
        <EmptyState
          icon={WrongLocationOutlinedIcon}
          title="There is no such page"
          action={<Button component={Link} to="/" variant="contained">To the overview</Button>}
        >
          The link may be outdated or mistyped. Use the side menu or go back to the overview.
        </EmptyState>
      </div>
    </AdminPageLayout>
  );
}
