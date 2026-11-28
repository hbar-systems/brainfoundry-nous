// Role picker glue (2026-10-27). Pure functions; ui/components/RolePicker.js calls these and
// tests/test_roles.py runs them under node.
//
// A role's layout is a few structural answers (first, panes, side, width, never) with the same ids as
// docs/personalize-interview.md. They go over the owner's own answers, so the look the owner chose
// (tone, face, weight, size, voice) stays; the bridge keeps the previous layout for undo.

const ROLE_KEYS = ['first', 'panes', 'side', 'width', 'never']

function mergeAnswers(current, roleLayout) {
  const out = Object.assign({}, current || {})
  for (const k of ROLE_KEYS) {
    if (roleLayout && Object.prototype.hasOwnProperty.call(roleLayout, k)) {
      out[k] = Array.isArray(roleLayout[k]) ? roleLayout[k].slice() : roleLayout[k]
    }
  }
  return out
}

// What the role's button says, and whether it can be pressed.
function buttonFor(role, hasRole) {
  // a chosen role whose apps did not all install (a failed clone) can be pressed again (D74 read, SEQ-1122-eed7cb)
  if (role.current) return role.available && role.to_install && role.to_install.length ? { label: 'Finish installing', enabled: true } : { label: 'Your role', enabled: false }
  if (!role.available) return { label: 'Not ready yet', enabled: false }
  return { label: hasRole ? 'Switch to this' : 'Start here', enabled: true }
}

// One line under the card: what pressing it will do.
function installLine(role) {
  if (!role.available) return role.reason || ''
  const n = (role.to_install || []).length
  if (!n) return 'Everything it needs is already here.'
  return `Installs ${n} app${n === 1 ? '' : 's'}: ${role.to_install.join(', ')}. Nothing is removed.`
}

module.exports = { mergeAnswers, buttonFor, installLine, ROLE_KEYS }
