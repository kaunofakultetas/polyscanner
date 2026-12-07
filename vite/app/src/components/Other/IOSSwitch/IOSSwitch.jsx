// -----------------------------------------------------------
//  [*] Other — IOSSwitch
//
//  iOS-style toggle (ported from the house fisingas
//  project): a styled MUI <Switch> with a round thumb and a
//  pill track that turns burgundy when checked. Takes all
//  the usual Switch props (checked, onChange, disabled, ...).
//
//  Used by:
//    - StreamsPanel, JobsPanel, MaintenancePanel (System) —
//      the pause / enable / compression switches
//    - LiveDeviations — "only above costs"
// -----------------------------------------------------------

import { styled } from '@mui/material/styles';
import Switch from '@mui/material/Switch';







// -----------------------------------------------------------
// IOSSwitch (default export)
// -----------------------------------------------------------
//
// The styled switch itself — 42 × 26 px, no ripple; the
// focus ring is the green thumb border of the original.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

const IOSSwitch = styled((props) => (
  <Switch focusVisibleClassName=".Mui-focusVisible" disableRipple {...props} />
))(({ theme }) => ({
  width: 42,
  height: 26,
  padding: 0,
  '& .MuiSwitch-switchBase': {
    padding: 0,
    margin: 2,
    transitionDuration: '300ms',
    '&.Mui-checked': {
      transform: 'translateX(16px)',
      color: '#fff',
      '& + .MuiSwitch-track': {
        backgroundColor: theme.palette.primary.main,
        opacity: 1,
        border: 0,
      },
      '&.Mui-disabled + .MuiSwitch-track': {
        opacity: 0.5,
      },
    },
    '&.Mui-focusVisible .MuiSwitch-thumb': {
      color: '#33cf4d',
      border: '6px solid #fff',
    },
    '&.Mui-disabled .MuiSwitch-thumb': {
      color: theme.palette.grey[100],
    },
    '&.Mui-disabled + .MuiSwitch-track': {
      opacity: 0.7,
    },
  },
  '& .MuiSwitch-thumb': {
    boxSizing: 'border-box',
    width: 22,
    height: 22,
  },
  '& .MuiSwitch-track': {
    borderRadius: 26 / 2,
    backgroundColor: '#E9E9EA',
    opacity: 1,
    transition: theme.transitions.create(['background-color'], {
      duration: 500,
    }),
  },
}));

export default IOSSwitch;
