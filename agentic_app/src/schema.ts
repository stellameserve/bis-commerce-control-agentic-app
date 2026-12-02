/**
 * Shared data-model brief injected into every agent prompt. The agents cannot see
 * the service, so anything not written here is invisible to them.
 */
export const CCL_SCHEMA_BRIEF = `
DATA MODEL — BIS Commerce Control List and Commerce Country Chart.
One polygon layer and seven related tables. They join on three keys:
  iso3          a destination, e.g. 'CHN'. 200 destinations in total.
  eccn          an Export Control Classification Number, e.g. '0A501'. 638 entries.
  control_code  a Country Chart column, e.g. 'NS2' = reason 'NS' + column 2.

country_chart (polygon layer, 1 row per destination, 200 rows)
  Keys: iso3, iso2, country_name, continent, living_atlas_name, la_long_name
  Embargo: embargoed (0/1), embargo_note
  Chart column flags (0/1): cb_1 cb_2 cb_3, np_1 np_2, ns_1 ns_2, mt_1,
    rs_1 rs_2, fc_1, cc_1 cc_2 cc_3, at_1 at_2
  Country Group flags (0/1): cg_a_1..cg_a_6, cg_b, cg_d_1..cg_d_5, cg_e_1, cg_e_2
  Rollups: n_eccns_total, n_eccns_lic_required, n_eccns_any_licence,
    n_eccns_embargo, n_eccns_no_lic_by_chart, n_eccns_not_by_chart,
    n_eccns_no_controls, n_eccns_ns/cb/np/mt/rs/fc/cc/at, pct_eccns_any_licence
  Summaries: columns_marked_x, columns_marked_x_names, n_columns_marked_x,
    country_groups, country_group_names, chart_footnotes
  CAUTION: the ns_2 style flags are the literal X on the chart. They are 0 for
  embargoed destinations even though a licence IS required there. Use embargoed=1
  alongside them, or use country_chart_cells which already folds embargo in.

eccns (1 row per ECCN, 638 rows)
  eccn, heading, category, category_title, product_group, product_group_title,
  reason_for_control (comma list), reason_codes / reason_names (pipe lists),
  country_chart_columns (pipe list, e.g. 'AT1|FC1|NS1|RS1'), uses_country_chart,
  has_controls, n_controls, n_country_chart_controls,
  license_exception_codes / license_exception_names (pipe lists),
  license_exceptions, license_requirement_notes, items, notes,
  related_controls, related_definitions, ecfr_url, bis_interactive_ccl_url

eccn_country_determinations (1 row per ECCN x destination, 127,600 rows)
  eccn, iso3, country_name, determination, license_required, embargoed,
  category, product_group, control_codes, reason_codes, reason_names,
  country_groups, chart_footnotes, n_chart_controls,
  n_chart_controls_matched, n_non_chart_controls
  determination is exactly one of:
    'license_required', 'embargo_see_part_746',
    'no_license_required_by_country_chart', 'not_determined_by_country_chart',
    'no_controls_listed'
  CAUTION: "needs a licence" is determination IN
  ('license_required','embargo_see_part_746'). Using only 'license_required'
  silently drops Cuba, Iran, North Korea and Syria.

eccn_controls (1 row per Control(s) line in an ECCN entry, 1,584 rows)
  eccn, control_code, reason_code, reason_name, chart_reason_code, chart_column,
  control_seq, control_text, country_chart_text, applies_to_entire_entry,
  uses_country_chart

country_chart_cells (1 row per destination x chart column, 3,200 rows)
  iso3, country_name, control_code, reason_code, reason_name, chart_column,
  license_required (0/1), basis, chart_footnotes
  basis is 'country_chart_x' (marked X), 'embargo_see_part_746' (embargo), or
  'none' (no licence required). This table already folds embargo in, so it is the
  best source for "how many destinations require column X".

country_groups (1 row per destination x group, 2,800 rows)
  iso3, country_name, group_code (e.g. 'A:1','B','D:5'), group_name, member (0/1)

eccn_license_exceptions (1 row per ECCN x exception, 1,186 rows)
  eccn, license_exception_code (e.g. 'GBS','LVS','STA'), license_exception_name,
  eligibility, ear_reference

acronyms (lookup, 87 rows)
  kind, code, name, ear_reference, property
  kind is one of 'country_chart_column', 'reason_for_control', 'license_exception',
  'country_group', 'ccl_category', 'ccl_product_group'.
  For 'country_chart_column' the property column gives the matching
  country_chart field name, e.g. code 'NS2' -> property 'ns_2'.

HOW TO ANSWER BY JOINING
  ECCNs needing a licence to a destination:
    eccn_country_determinations WHERE iso3='CHN'
      AND determination IN ('license_required','embargo_see_part_746')
  Destinations needing a licence for an ECCN:
    eccn_country_determinations WHERE eccn='0A501'
      AND determination IN ('license_required','embargo_see_part_746')
  Destinations a chart column catches:
    country_chart_cells WHERE control_code='NS2' AND license_required=1
  Which chart columns an ECCN uses:
    eccns.country_chart_columns, or eccn_controls WHERE eccn='0A501'
  Which ECCNs a licence exception covers:
    eccn_license_exceptions WHERE license_exception_code='GBS'
  Whether a destination is in a Country Group:
    country_groups WHERE iso3='JPN' AND group_code='A:1' AND member=1
  Turning a code into plain English:
    acronyms WHERE kind='...' AND code='...'
  Pipe-delimited columns need LIKE, not '=', e.g.
    eccns WHERE license_exception_codes LIKE '%GBS%'
`.trim();
