#pragma once
#include <cstdint>

// Request-only exposure-intent synchronization. No Android API, sensor results,
// analog gain, frame-rate policy, I/O, heap allocation or timing arithmetic.
namespace x17 { namespace exposure {

enum class Mode : std::uint8_t { app, manual, shutter, iso };

// present: the original unmodified client request contains this entry.
// valid: the caller verified its exact metadata type, count and domain. A
// supplied wrong-type entry must be {true,false,...}, not disguised as absent.
// Nonpositive ISO/time is rejected here as well. Absent fields are {false,false}.
// For AE the caller validates its enum; zero means off, nonzero means automatic.
template<class T> struct Field {
    bool present=false;
    bool valid=false;
    T value{};
};
struct VendorInput {
    Field<std::int32_t> selector;
    Field<std::int64_t> use_value;
    Field<std::int32_t> use_iso;
};
// Independently checked tag-registration types for writing a priority request:
// selector INT32, use_value INT64, use_iso INT32 (one element each).
// Request-value validity never substitutes for these capabilities.
struct VendorSchema {
    bool selector_valid=false;
    bool use_value_valid=false;
    bool use_iso_valid=false;
};
struct Input {
    Mode mode=Mode::app;
    Field<std::int32_t> iso;
    Field<std::int64_t> exposure_ns;
    Field<std::uint8_t> ae;
    VendorInput vendor;
    VendorSchema vendor_writable;
};
struct Pair {
    std::int32_t iso=0;
    std::int64_t exposure_ns=0;
};
enum class IntentKind : std::uint8_t { none, iso, shutter };
struct Intent {
    IntentKind kind=IntentKind::none;
    std::int32_t iso=0;
    std::int64_t exposure_ns=0;
};
// One State per ordered capture-session request stream. Retain only after a
// complete metadata rewrite succeeds. Never feed back policy-mutated requests
// or capture-result values. Reset on session replacement/reconfigure/flush.
struct State {
    bool seen=false;
    Mode mode=Mode::app;
    Field<std::int32_t> previous_iso;
    Field<std::int64_t> previous_ns;
    Intent previous_vendor;
    Pair resolved;
};
enum class Status : std::uint8_t {
    pass_through, // APP auto: no edits; next_state is empty.
    apply,        // Complete requested pair and canonical control-tag edits.
    incomplete,  // A needed current-request field is absent; no cached fill.
    invalid,     // Type/flags/domain invalid; no edits.
    unsupported  // Priority tag write schema not explicitly verified; no edits.
};
enum class VendorAction : std::uint8_t { keep, erase, set };
struct VendorValues {
    std::int32_t selector=0;
    std::int64_t use_value=0;
    std::int32_t use_iso=0;
};
struct Decision {
    Status status=Status::pass_through;
    bool write_pair=false;
    Pair requested; // Intended ISO/time, NEVER an observed sensor result.
    bool write_ae=false;
    std::uint8_t ae=0;
    VendorAction vendor_action=VendorAction::keep;
    VendorValues vendor;
    State next_state;
};
inline void reset(State& state) noexcept { state={}; }

namespace detail {
template<class T> inline bool malformed(const Field<T>& f) noexcept {
    return f.present != f.valid;
}
inline Decision no_edit(Status status) noexcept {
    Decision d{};
    d.status=status;
    return d;
}
inline Status read_intent(const VendorInput& v, Intent& intent) noexcept {
    if (malformed(v.selector) || malformed(v.use_value) || malformed(v.use_iso))
        return Status::invalid;
    if (!v.selector.present && !v.use_value.present && !v.use_iso.present)
        return Status::apply;
    if (!v.selector.present) return Status::incomplete;
    if (v.selector.value!=0 && v.selector.value!=1) return Status::invalid;
    if (!v.use_value.present) return Status::incomplete;
    if (v.selector.value==0) {
        // 8 selects explicit ISO-value semantics; it is NOT 8x analog gain.
        if (v.use_value.value!=8) return Status::invalid;
        if (!v.use_iso.present) return Status::incomplete;
        if (v.use_iso.value<=0) return Status::invalid;
        intent.kind=IntentKind::iso;
        intent.iso=v.use_iso.value;
    } else {
        // Shutter priority uses nanoseconds; a residual ISO field is not active.
        if (v.use_value.value<=0 || (v.use_iso.present && v.use_iso.value<0))
            return Status::invalid;
        intent.kind=IntentKind::shutter;
        intent.exposure_ns=v.use_value.value;
    }
    return Status::apply;
}
} // namespace detail

// Pure proposal: neither Input nor State is mutated. On apply, write both
// standard fields plus ALL AE/vendor edits into a fresh metadata clone. Publish
// it only after every operation succeeds, then commit next_state. On rejected
// input, clear state using next_state but do not submit a partially edited copy.
inline Decision decide(const Input& input, const State& state) noexcept {
    if (input.mode!=Mode::app && input.mode!=Mode::manual &&
        input.mode!=Mode::shutter && input.mode!=Mode::iso)
        return detail::no_edit(Status::invalid);
    if (detail::malformed(input.ae)) return detail::no_edit(Status::invalid);
    if (input.mode==Mode::app) {
        if (!input.ae.present) return detail::no_edit(Status::incomplete);
        // The original app request owns auto/its own priority controls. Do not
        // replay our manual pair, synthesize settings, or consume invalid but
        // inactive manual entries. The outgoing clone must be from this input,
        // never a previous rewritten request, so old forced edits cannot leak.
        if (input.ae.value!=0) return detail::no_edit(Status::pass_through);
    }
    if (detail::malformed(input.iso) || detail::malformed(input.exposure_ns) ||
        (input.iso.present && input.iso.value<=0) ||
        (input.exposure_ns.present && input.exposure_ns.value<=0))
        return detail::no_edit(Status::invalid);
    Intent vendor{};
    const Status parsed=detail::read_intent(input.vendor,vendor);
    if (parsed!=Status::apply) return detail::no_edit(parsed);

    // A current complete vendor command may supply its selected axis. Missing
    // the other axis is still incomplete; never borrow it from session history.
    if ((!input.iso.present && vendor.kind!=IntentKind::iso) ||
        (!input.exposure_ns.present && vendor.kind!=IntentKind::shutter))
        return detail::no_edit(Status::incomplete);
    const bool priority=input.mode==Mode::shutter || input.mode==Mode::iso;
    if (priority && (!input.vendor_writable.selector_valid ||
                     !input.vendor_writable.use_value_valid ||
                     !input.vendor_writable.use_iso_valid))
        return detail::no_edit(Status::unsupported);

    const bool continuity=state.seen && state.mode==input.mode &&
                          state.resolved.iso>0 && state.resolved.exposure_ns>0;
    Pair resolved{
        input.iso.present ? input.iso.value : vendor.iso,
        input.exposure_ns.present ? input.exposure_ns.value : vendor.exposure_ns
    };
    // A stable standard template need not reflect a more recent vendor request.
    // Only retain a resolved axis if that standard axis is valid and explicitly
    // still present now. A changed standard value supersedes stable vendor tags.
    if (continuity && input.iso.present && state.previous_iso.present &&
        state.previous_iso.valid && input.iso.value==state.previous_iso.value)
        resolved.iso=state.resolved.iso;
    if (continuity && input.exposure_ns.present && state.previous_ns.present &&
        state.previous_ns.valid && input.exposure_ns.value==state.previous_ns.value)
        resolved.exposure_ns=state.resolved.exposure_ns;
    // If both representations change in one request, the complete changed
    // vendor control is authoritative (the original request-parser convention).
    // Stable stale vendor fields must NOT undo a changed standard control.
    if (vendor.kind==IntentKind::iso && (!continuity ||
        state.previous_vendor.kind!=IntentKind::iso ||
        vendor.iso!=state.previous_vendor.iso))
        resolved.iso=vendor.iso;
    if (vendor.kind==IntentKind::shutter && (!continuity ||
        state.previous_vendor.kind!=IntentKind::shutter ||
        vendor.exposure_ns!=state.previous_vendor.exposure_ns))
        resolved.exposure_ns=vendor.exposure_ns;

    Decision d{};
    d.status=Status::apply;
    d.write_pair=true;
    d.requested=resolved;
    d.write_ae=true;
    d.ae=priority ? 1 : 0;
    d.vendor_action=priority ? VendorAction::set : VendorAction::erase;
    if (input.mode==Mode::shutter) {
        d.vendor={1,resolved.exposure_ns,0}; // Explicitly clear residual ISO.
    } else if (input.mode==Mode::iso) {
        d.vendor={0,8,resolved.iso}; // Explicit-ISO selector, not sensor gain.
    }
    d.next_state.seen=true;
    d.next_state.mode=input.mode;
    d.next_state.previous_iso=input.iso;
    d.next_state.previous_ns=input.exposure_ns;
    d.next_state.previous_vendor=vendor;
    d.next_state.resolved=resolved;
    return d;
}

}} // namespace x17::exposure
