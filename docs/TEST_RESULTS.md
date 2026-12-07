# Test report

This report is the unedited result of running the test suite and the command-line demonstration of this
repository. To reproduce it, run the commands shown in each section from the repository root.

## Summary

- **Result: 242 passed in 13.37s**
- Tests: 242 collected, 242 passed, 0 failed, 0 errors, 0 skipped
- Exit code of `pytest`: 0; exit code of `python -m ambient_iot`: 0
- Date: 2026-12-07
- Environment: Python 3.12.10, NumPy 1.26.4, pytest 9.2.0, Darwin x86_64

## Results per test file

| Test file | What it verifies | Tests | Passed | Failed |
|---|---|---:|---:|---:|
| `tests/test_ambient_iot.py` | Original tests: CRC-16, Manchester coding, uncoded OOK BER, free-space loss, backscatter link budget | 8 | 8 | 0 |
| `tests/test_coding.py` | LTE convolutional code (generators, tail-biting, Viterbi decoding, error correction) and block repetition | 15 | 15 | 0 |
| `tests/test_phy.py` | BPSK, soft detection, coded PDRCH chain, coding gain, repetition gain | 23 | 23 | 0 |
| `tests/test_r2d.py` | OFDM-based OOK waveform, frame structure, timing acquisition, Manchester time tracking, R2D BER | 31 | 31 | 0 |
| `tests/test_link_budget.py` | Device types 1/2a/2b/C, active link, reflection amplifier, scenarios D1/D2, topologies 1/2 | 29 | 29 | 0 |
| `tests/test_energy.py` | Harvested power, ON/OFF hysteresis, duty cycle, energy check before a transmission | 13 | 13 | 0 |
| `tests/test_mac.py` | Paging addressing, contention-based and contention-free access, duplicate avoidance, segmentation, retransmission | 28 | 28 | 0 |
| `tests/test_workflow.py` | End-to-end inventory: coverage, stage ordering, segmentation, retransmissions, energy limits, deployments | 20 | 20 | 0 |
| `tests/test_cli.py` | Command-line sections, preserved original output, options, module entry point | 21 | 21 | 0 |
| `tests/test_documentation.py` | Author line and docstrings in every Python file | 54 | 54 | 0 |
| **Total** | | **242** | **242** | **0** |

## Coverage of the reference document

Which tests verify each topic of `Ambient IoT.pdf`.

| Topic in the document | Verified by |
|---|---|
| D2R modulation OOK and BPSK | `test_ambient_iot.py::test_ber_matches_theory`, `test_phy.py::test_bpsk_ber_matches_theory`, `test_phy.py::test_bpsk_gains_6db_over_ook` |
| Manchester line coding | `test_ambient_iot.py::test_manchester_roundtrip_noiseless`, `test_phy.py::test_manchester_encode_supports_batches` |
| Convolutional code with the LTE generator polynomials | `test_coding.py::test_impulse_response_matches_lte_generators`, `test_coding.py::test_corrects_seven_hard_errors_per_block`, `test_phy.py::test_convolutional_code_provides_coding_gain` |
| Block-level repetition within a PDRCH transmission | `test_coding.py::test_combining_averages_out_noise`, `test_phy.py::test_block_repetition_extends_coverage`, `test_phy.py::test_each_doubling_of_repetitions_gains_about_3db` |
| OFDM-based OOK with several chips per OFDM symbol on R2D | `test_r2d.py::test_envelope_follows_the_chips`, `test_r2d.py::test_waveform_occupies_only_the_allocated_subcarriers`, `test_r2d.py::test_round_trip_for_several_chip_rates` |
| Time synchronisation on the R2D preamble after the start indicator | `test_r2d.py::test_frame_structure`, `test_r2d.py::test_timing_acquisition_finds_the_frame_start` |
| Manchester coding enables chip-level time tracking | `test_r2d.py::test_manchester_transitions_enable_time_tracking` |
| Device types 1, 2a, 2b, C | `test_link_budget.py::test_device_catalogue_matches_classification`, `test_link_budget.py::test_coverage_grows_with_device_capability` |
| Rel-20 transmit power and 50 to 500 m distance of active devices | `test_link_budget.py::test_active_devices_have_rel20_transmit_power_ranges`, `test_link_budget.py::test_active_devices_cover_the_rel20_evaluation_distances` |
| Deployment scenarios D1 / D2 and topologies 1 / 2 | `test_link_budget.py::test_topology_2_uses_a_ue_class_reader`, `test_link_budget.py::test_scenario_d2_adds_penetration_loss_for_a_base_station_reader` |
| ON/OFF cycle of energy-harvesting devices | `test_energy.py::test_device_turns_on_and_off_with_hysteresis`, `test_energy.py::test_simulated_availability_matches_the_closed_form` |
| Reader must not request more than the accumulated energy | `test_energy.py::test_reader_must_not_request_more_than_the_accumulated_energy`, `test_workflow.py::test_reader_limits_segments_to_the_accumulated_energy` |
| Paging identifies a device or group and avoids duplicate responses | `test_mac.py::test_paging_addresses_devices_by_identifier`, `test_mac.py::test_paging_addresses_devices_by_group`, `test_mac.py::test_devices_avoid_duplicate_responses_to_the_same_transaction` |
| Random access with access occasions, rounds and re-access | `test_mac.py::test_contention_based_access_identifies_every_device_exactly_once`, `test_mac.py::test_collisions_trigger_reader_controlled_re_access` |
| Contention-free access with dedicated resources | `test_mac.py::test_contention_free_access_uses_dedicated_occasions` |
| D2R segmentation without sequence numbers | `test_mac.py::test_large_data_block_is_segmented_with_a_last_indication`, `test_mac.py::test_segment_header_has_two_indications_and_no_sequence_number` |
| Reader-triggered retransmission of a segment | `test_mac.py::test_reader_triggers_retransmission_of_a_lost_segment`, `test_workflow.py::test_low_snr_causes_reader_triggered_retransmissions` |
| Complete procedure from paging to data delivery | `test_workflow.py::test_every_device_in_coverage_is_served`, `test_workflow.py::test_stages_are_passed_in_order` |

## Full test output

Command: `pytest -v --durations=10`

```
================================================= test session starts ==================================================
platform darwin -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- /Library/Frameworks/Python.framework/Versions/3.12/bin/python3
rootdir: .
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0
collecting ... collected 242 items

tests/test_ambient_iot.py::test_crc16_ccitt_check_value PASSED                                                   [  0%]
tests/test_ambient_iot.py::test_manchester_roundtrip_noiseless PASSED                                            [  0%]
tests/test_ambient_iot.py::test_frame_crc_detects_error PASSED                                                   [  1%]
tests/test_ambient_iot.py::test_ber_matches_theory[True] PASSED                                                  [  1%]
tests/test_ambient_iot.py::test_ber_matches_theory[False] PASSED                                                 [  2%]
tests/test_ambient_iot.py::test_fspl_known_value PASSED                                                          [  2%]
tests/test_ambient_iot.py::test_backscatter_falls_40db_per_decade PASSED                                         [  2%]
tests/test_ambient_iot.py::test_lower_sensitivity_device_reaches_further PASSED                                  [  3%]
tests/test_cli.py::test_default_run_prints_every_section[BER, Manchester-OOK backscatter (peak chip SNR)] PASSED [  3%]
tests/test_cli.py::test_default_run_prints_every_section[Packet: 120 bits] PASSED                                [  4%]
tests/test_cli.py::test_default_run_prints_every_section[Link budget @ 900 MHz, Ptx 30 dBm] PASSED               [  4%]
tests/test_cli.py::test_default_run_prints_every_section[D2R (PDRCH) uncoded BER, Manchester-BPSK] PASSED        [  4%]
tests/test_cli.py::test_default_run_prints_every_section[D2R (PDRCH) BLER] PASSED                                [  5%]
tests/test_cli.py::test_default_run_prints_every_section[R2D (PRDCH) OFDM-based OOK] PASSED                      [  5%]
tests/test_cli.py::test_default_run_prints_every_section[Device types 1 / 2a / 2b / C @ 900 MHz, reader 30 dBm] PASSED [  6%]
tests/test_cli.py::test_default_run_prints_every_section[Energy harvesting, RF only] PASSED                      [  6%]
tests/test_cli.py::test_default_run_prints_every_section[Inventory workflow: 20 devices] PASSED                  [  7%]
tests/test_cli.py::test_original_output_is_preserved PASSED                                                      [  7%]
tests/test_cli.py::test_default_run_reports_all_device_types PASSED                                              [  7%]
tests/test_cli.py::test_default_run_shows_expected_results PASSED                                                [  8%]
tests/test_cli.py::test_deployment_options_change_the_link_budget PASSED                                         [  8%]
tests/test_cli.py::test_reader_power_and_frequency_options PASSED                                                [  9%]
tests/test_cli.py::test_sensitivity_option_shifts_every_device_type PASSED                                       [  9%]
tests/test_cli.py::test_invalid_option_values_are_rejected PASSED                                                [  9%]
tests/test_cli.py::test_format_duration[0.009-9.0 ms] PASSED                                                     [ 10%]
tests/test_cli.py::test_format_duration[75.2-75.2 s] PASSED                                                      [ 10%]
tests/test_cli.py::test_format_duration[7200.0-2.0 h] PASSED                                                     [ 11%]
tests/test_cli.py::test_format_duration[inf-never] PASSED                                                        [ 11%]
tests/test_cli.py::test_module_entry_point_runs PASSED                                                           [ 11%]
tests/test_coding.py::test_impulse_response_matches_lte_generators PASSED                                        [ 12%]
tests/test_coding.py::test_encoder_is_rate_one_third_and_tail_biting PASSED                                      [ 12%]
tests/test_coding.py::test_encoder_is_linear PASSED                                                              [ 13%]
tests/test_coding.py::test_batch_encoding_matches_single_blocks PASSED                                           [ 13%]
tests/test_coding.py::test_noiseless_round_trip[1] PASSED                                                        [ 14%]
tests/test_coding.py::test_noiseless_round_trip[5] PASSED                                                        [ 14%]
tests/test_coding.py::test_noiseless_round_trip[6] PASSED                                                        [ 14%]
tests/test_coding.py::test_noiseless_round_trip[7] PASSED                                                        [ 15%]
tests/test_coding.py::test_noiseless_round_trip[40] PASSED                                                       [ 15%]
tests/test_coding.py::test_noiseless_round_trip[112] PASSED                                                      [ 16%]
tests/test_coding.py::test_corrects_seven_hard_errors_per_block PASSED                                           [ 16%]
tests/test_coding.py::test_soft_decisions_outperform_hard_decisions PASSED                                       [ 16%]
tests/test_coding.py::test_repetition_and_combining_are_inverse PASSED                                           [ 17%]
tests/test_coding.py::test_combining_averages_out_noise PASSED                                                   [ 17%]
tests/test_coding.py::test_invalid_inputs_are_rejected PASSED                                                    [ 18%]
tests/test_documentation.py::test_expected_files_are_present PASSED                                              [ 18%]
tests/test_documentation.py::test_python_file_names_its_author[src/ambient_iot/__init__.py] PASSED               [ 19%]
tests/test_documentation.py::test_python_file_names_its_author[src/ambient_iot/__main__.py] PASSED               [ 19%]
tests/test_documentation.py::test_python_file_names_its_author[src/ambient_iot/cli.py] PASSED                    [ 19%]
tests/test_documentation.py::test_python_file_names_its_author[src/ambient_iot/coding.py] PASSED                 [ 20%]
tests/test_documentation.py::test_python_file_names_its_author[src/ambient_iot/devices.py] PASSED                [ 20%]
tests/test_documentation.py::test_python_file_names_its_author[src/ambient_iot/energy.py] PASSED                 [ 21%]
tests/test_documentation.py::test_python_file_names_its_author[src/ambient_iot/link_budget.py] PASSED            [ 21%]
tests/test_documentation.py::test_python_file_names_its_author[src/ambient_iot/mac.py] PASSED                    [ 21%]
tests/test_documentation.py::test_python_file_names_its_author[src/ambient_iot/phy.py] PASSED                    [ 22%]
tests/test_documentation.py::test_python_file_names_its_author[src/ambient_iot/r2d.py] PASSED                    [ 22%]
tests/test_documentation.py::test_python_file_names_its_author[src/ambient_iot/workflow.py] PASSED               [ 23%]
tests/test_documentation.py::test_python_file_names_its_author[tests/test_ambient_iot.py] PASSED                 [ 23%]
tests/test_documentation.py::test_python_file_names_its_author[tests/test_cli.py] PASSED                         [ 23%]
tests/test_documentation.py::test_python_file_names_its_author[tests/test_coding.py] PASSED                      [ 24%]
tests/test_documentation.py::test_python_file_names_its_author[tests/test_documentation.py] PASSED               [ 24%]
tests/test_documentation.py::test_python_file_names_its_author[tests/test_energy.py] PASSED                      [ 25%]
tests/test_documentation.py::test_python_file_names_its_author[tests/test_link_budget.py] PASSED                 [ 25%]
tests/test_documentation.py::test_python_file_names_its_author[tests/test_mac.py] PASSED                         [ 26%]
tests/test_documentation.py::test_python_file_names_its_author[tests/test_phy.py] PASSED                         [ 26%]
tests/test_documentation.py::test_python_file_names_its_author[tests/test_r2d.py] PASSED                         [ 26%]
tests/test_documentation.py::test_python_file_names_its_author[tests/test_workflow.py] PASSED                    [ 27%]
tests/test_documentation.py::test_every_function_and_class_is_documented[src/ambient_iot/__init__.py] PASSED     [ 27%]
tests/test_documentation.py::test_every_function_and_class_is_documented[src/ambient_iot/__main__.py] PASSED     [ 28%]
tests/test_documentation.py::test_every_function_and_class_is_documented[src/ambient_iot/cli.py] PASSED          [ 28%]
tests/test_documentation.py::test_every_function_and_class_is_documented[src/ambient_iot/coding.py] PASSED       [ 28%]
tests/test_documentation.py::test_every_function_and_class_is_documented[src/ambient_iot/devices.py] PASSED      [ 29%]
tests/test_documentation.py::test_every_function_and_class_is_documented[src/ambient_iot/energy.py] PASSED       [ 29%]
tests/test_documentation.py::test_every_function_and_class_is_documented[src/ambient_iot/link_budget.py] PASSED  [ 30%]
tests/test_documentation.py::test_every_function_and_class_is_documented[src/ambient_iot/mac.py] PASSED          [ 30%]
tests/test_documentation.py::test_every_function_and_class_is_documented[src/ambient_iot/phy.py] PASSED          [ 30%]
tests/test_documentation.py::test_every_function_and_class_is_documented[src/ambient_iot/r2d.py] PASSED          [ 31%]
tests/test_documentation.py::test_every_function_and_class_is_documented[src/ambient_iot/workflow.py] PASSED     [ 31%]
tests/test_documentation.py::test_every_function_and_class_is_documented[tests/test_ambient_iot.py] PASSED       [ 32%]
tests/test_documentation.py::test_every_function_and_class_is_documented[tests/test_cli.py] PASSED               [ 32%]
tests/test_documentation.py::test_every_function_and_class_is_documented[tests/test_coding.py] PASSED            [ 33%]
tests/test_documentation.py::test_every_function_and_class_is_documented[tests/test_documentation.py] PASSED     [ 33%]
tests/test_documentation.py::test_every_function_and_class_is_documented[tests/test_energy.py] PASSED            [ 33%]
tests/test_documentation.py::test_every_function_and_class_is_documented[tests/test_link_budget.py] PASSED       [ 34%]
tests/test_documentation.py::test_every_function_and_class_is_documented[tests/test_mac.py] PASSED               [ 34%]
tests/test_documentation.py::test_every_function_and_class_is_documented[tests/test_phy.py] PASSED               [ 35%]
tests/test_documentation.py::test_every_function_and_class_is_documented[tests/test_r2d.py] PASSED               [ 35%]
tests/test_documentation.py::test_every_function_and_class_is_documented[tests/test_workflow.py] PASSED          [ 35%]
tests/test_documentation.py::test_public_functions_document_their_parameters_and_result[src/ambient_iot/__init__.py] PASSED [ 36%]
tests/test_documentation.py::test_public_functions_document_their_parameters_and_result[src/ambient_iot/__main__.py] PASSED [ 36%]
tests/test_documentation.py::test_public_functions_document_their_parameters_and_result[src/ambient_iot/cli.py] PASSED [ 37%]
tests/test_documentation.py::test_public_functions_document_their_parameters_and_result[src/ambient_iot/coding.py] PASSED [ 37%]
tests/test_documentation.py::test_public_functions_document_their_parameters_and_result[src/ambient_iot/devices.py] PASSED [ 38%]
tests/test_documentation.py::test_public_functions_document_their_parameters_and_result[src/ambient_iot/energy.py] PASSED [ 38%]
tests/test_documentation.py::test_public_functions_document_their_parameters_and_result[src/ambient_iot/link_budget.py] PASSED [ 38%]
tests/test_documentation.py::test_public_functions_document_their_parameters_and_result[src/ambient_iot/mac.py] PASSED [ 39%]
tests/test_documentation.py::test_public_functions_document_their_parameters_and_result[src/ambient_iot/phy.py] PASSED [ 39%]
tests/test_documentation.py::test_public_functions_document_their_parameters_and_result[src/ambient_iot/r2d.py] PASSED [ 40%]
tests/test_documentation.py::test_public_functions_document_their_parameters_and_result[src/ambient_iot/workflow.py] PASSED [ 40%]
tests/test_energy.py::test_dbm_to_w PASSED                                                                       [ 40%]
tests/test_energy.py::test_tx_energy_is_duration_times_power PASSED                                              [ 41%]
tests/test_energy.py::test_duty_cycle_is_harvest_over_load PASSED                                                [ 41%]
tests/test_energy.py::test_device_is_always_on_when_harvest_covers_the_load PASSED                               [ 42%]
tests/test_energy.py::test_device_never_recharges_without_harvesting PASSED                                      [ 42%]
tests/test_energy.py::test_thresholds_must_be_ordered PASSED                                                     [ 42%]
tests/test_energy.py::test_harvested_power_combines_rf_and_other_sources PASSED                                  [ 43%]
tests/test_energy.py::test_device_turns_on_and_off_with_hysteresis PASSED                                        [ 43%]
tests/test_energy.py::test_off_device_consumes_nothing PASSED                                                    [ 44%]
tests/test_energy.py::test_storage_saturates_and_never_goes_negative PASSED                                      [ 44%]
tests/test_energy.py::test_simulated_availability_matches_the_closed_form PASSED                                 [ 45%]
tests/test_energy.py::test_reader_must_not_request_more_than_the_accumulated_energy PASSED                       [ 45%]
tests/test_energy.py::test_off_device_cannot_transmit PASSED                                                     [ 45%]
tests/test_link_budget.py::test_device_catalogue_matches_classification[1-backscatter-peak_power_w0-False-indoor] PASSED [ 46%]
tests/test_link_budget.py::test_device_catalogue_matches_classification[2a-backscatter-peak_power_w1-True-indoor/outdoor] PASSED [ 46%]
tests/test_link_budget.py::test_device_catalogue_matches_classification[2b-active-peak_power_w2-True-indoor/outdoor] PASSED [ 47%]
tests/test_link_budget.py::test_device_catalogue_matches_classification[C-active-peak_power_w3-True-indoor/outdoor] PASSED [ 47%]
tests/test_link_budget.py::test_catalogue_lists_exactly_the_four_device_types PASSED                             [ 47%]
tests/test_link_budget.py::test_active_devices_have_rel20_transmit_power_ranges PASSED                           [ 48%]
tests/test_link_budget.py::test_only_amplified_backscatter_has_reflection_gain PASSED                            [ 48%]
tests/test_link_budget.py::test_get_device_lookup PASSED                                                         [ 49%]
tests/test_link_budget.py::test_default_link_is_unchanged PASSED                                                 [ 49%]
tests/test_link_budget.py::test_device_1_link_equals_default_link PASSED                                         [ 50%]
tests/test_link_budget.py::test_active_link_falls_20db_per_decade PASSED                                         [ 50%]
tests/test_link_budget.py::test_active_power_budget PASSED                                                       [ 50%]
tests/test_link_budget.py::test_active_power_requires_an_active_device PASSED                                    [ 51%]
tests/test_link_budget.py::test_active_device_defaults_to_maximum_power PASSED                                   [ 51%]
tests/test_link_budget.py::test_reflection_amplifier_adds_its_gain_to_the_backscatter_link PASSED                [ 52%]
tests/test_link_budget.py::test_coverage_grows_with_device_capability PASSED                                     [ 52%]
tests/test_link_budget.py::test_active_devices_cover_the_rel20_evaluation_distances[50.0-2b] PASSED              [ 52%]
tests/test_link_budget.py::test_active_devices_cover_the_rel20_evaluation_distances[50.0-C] PASSED               [ 53%]
tests/test_link_budget.py::test_active_devices_cover_the_rel20_evaluation_distances[500.0-2b] PASSED             [ 53%]
tests/test_link_budget.py::test_active_devices_cover_the_rel20_evaluation_distances[500.0-C] PASSED              [ 54%]
tests/test_link_budget.py::test_topology_2_uses_a_ue_class_reader PASSED                                         [ 54%]
tests/test_link_budget.py::test_scenario_d2_adds_penetration_loss_for_a_base_station_reader PASSED               [ 54%]
tests/test_link_budget.py::test_deployment_names_are_documented PASSED                                           [ 55%]
tests/test_link_budget.py::test_unknown_deployment_is_rejected[3-D1] PASSED                                      [ 55%]
tests/test_link_budget.py::test_unknown_deployment_is_rejected[1-D3] PASSED                                      [ 56%]
tests/test_link_budget.py::test_unknown_deployment_is_rejected[0-D2] PASSED                                      [ 56%]
tests/test_link_budget.py::test_explicit_overrides_take_precedence_over_presets PASSED                           [ 57%]
tests/test_link_budget.py::test_bistatic_range_requires_a_powered_device PASSED                                  [ 57%]
tests/test_link_budget.py::test_range_is_zero_when_the_link_never_closes PASSED                                  [ 57%]
tests/test_mac.py::test_paging_indicates_the_access_type PASSED                                                  [ 58%]
tests/test_mac.py::test_paging_addresses_all_devices_by_default PASSED                                           [ 58%]
tests/test_mac.py::test_paging_addresses_devices_by_identifier PASSED                                            [ 59%]
tests/test_mac.py::test_paging_addresses_devices_by_group PASSED                                                 [ 59%]
tests/test_mac.py::test_unavailable_device_does_not_hear_the_paging PASSED                                       [ 59%]
tests/test_mac.py::test_contention_based_access_identifies_every_device_exactly_once PASSED                      [ 60%]
tests/test_mac.py::test_access_statistics_are_consistent PASSED                                                  [ 60%]
tests/test_mac.py::test_access_efficiency_is_near_the_slotted_aloha_limit PASSED                                 [ 61%]
tests/test_mac.py::test_collisions_trigger_reader_controlled_re_access PASSED                                    [ 61%]
tests/test_mac.py::test_single_device_accesses_without_collision PASSED                                          [ 61%]
tests/test_mac.py::test_no_triggered_device_means_no_access_round PASSED                                         [ 62%]
tests/test_mac.py::test_reader_gives_up_after_max_rounds PASSED                                                  [ 62%]
tests/test_mac.py::test_contention_free_access_uses_dedicated_occasions PASSED                                   [ 63%]
tests/test_mac.py::test_shared_dedicated_occasion_collides PASSED                                                [ 63%]
tests/test_mac.py::test_devices_avoid_duplicate_responses_to_the_same_transaction PASSED                         [ 64%]
tests/test_mac.py::test_repeated_paging_collects_devices_that_were_unavailable PASSED                            [ 64%]
tests/test_mac.py::test_paging_must_offer_an_access_occasion PASSED                                              [ 64%]
tests/test_mac.py::test_small_data_block_is_not_segmented PASSED                                                 [ 65%]
tests/test_mac.py::test_large_data_block_is_segmented_with_a_last_indication PASSED                              [ 65%]
tests/test_mac.py::test_segment_size_must_be_positive PASSED                                                     [ 66%]
tests/test_mac.py::test_segment_header_has_two_indications_and_no_sequence_number PASSED                         [ 66%]
tests/test_mac.py::test_malformed_segment_bits_are_rejected PASSED                                               [ 66%]
tests/test_mac.py::test_reassembly_requires_exactly_one_last_segment_at_the_end[segments0] PASSED                [ 67%]
tests/test_mac.py::test_reassembly_requires_exactly_one_last_segment_at_the_end[segments1] PASSED                [ 67%]
tests/test_mac.py::test_reassembly_requires_exactly_one_last_segment_at_the_end[segments2] PASSED                [ 68%]
tests/test_mac.py::test_transfer_without_loss_uses_one_transmission_per_segment PASSED                           [ 68%]
tests/test_mac.py::test_reader_triggers_retransmission_of_a_lost_segment PASSED                                  [ 69%]
tests/test_mac.py::test_transfer_is_abandoned_after_max_attempts PASSED                                          [ 69%]
tests/test_phy.py::test_modulation_mappings PASSED                                                               [ 69%]
tests/test_phy.py::test_unknown_modulation_is_rejected PASSED                                                    [ 70%]
tests/test_phy.py::test_bpsk_ber_matches_theory PASSED                                                           [ 70%]
tests/test_phy.py::test_bpsk_gains_6db_over_ook PASSED                                                           [ 71%]
tests/test_phy.py::test_bpsk_needs_coherent_detection PASSED                                                     [ 71%]
tests/test_phy.py::test_manchester_encode_supports_batches PASSED                                                [ 71%]
tests/test_phy.py::test_soft_metric_sign_and_reliability PASSED                                                  [ 72%]
tests/test_phy.py::test_pdrch_round_trip[1-ook-True] PASSED                                                      [ 72%]
tests/test_phy.py::test_pdrch_round_trip[1-ook-False] PASSED                                                     [ 73%]
tests/test_phy.py::test_pdrch_round_trip[1-bpsk-True] PASSED                                                     [ 73%]
tests/test_phy.py::test_pdrch_round_trip[3-ook-True] PASSED                                                      [ 73%]
tests/test_phy.py::test_pdrch_round_trip[3-ook-False] PASSED                                                     [ 74%]
tests/test_phy.py::test_pdrch_round_trip[3-bpsk-True] PASSED                                                     [ 74%]
tests/test_phy.py::test_pdrch_transmission_length PASSED                                                         [ 75%]
tests/test_phy.py::test_pdrch_starts_with_uncoded_preamble PASSED                                                [ 75%]
tests/test_phy.py::test_pdrch_batch_matches_single_blocks PASSED                                                 [ 76%]
tests/test_phy.py::test_pdrch_decode_rejects_inconsistent_length PASSED                                          [ 76%]
tests/test_phy.py::test_pdrch_crc_flags_undecodable_block PASSED                                                 [ 76%]
tests/test_phy.py::test_convolutional_code_provides_coding_gain PASSED                                           [ 77%]
tests/test_phy.py::test_block_repetition_extends_coverage PASSED                                                 [ 77%]
tests/test_phy.py::test_each_doubling_of_repetitions_gains_about_3db PASSED                                      [ 78%]
tests/test_phy.py::test_coded_bpsk_outperforms_coded_ook PASSED                                                  [ 78%]
tests/test_phy.py::test_envelope_detection_costs_snr PASSED                                                      [ 78%]
tests/test_r2d.py::test_default_configuration PASSED                                                             [ 79%]
tests/test_r2d.py::test_invalid_configuration_is_rejected[kwargs0] PASSED                                        [ 79%]
tests/test_r2d.py::test_invalid_configuration_is_rejected[kwargs1] PASSED                                        [ 80%]
tests/test_r2d.py::test_invalid_configuration_is_rejected[kwargs2] PASSED                                        [ 80%]
tests/test_r2d.py::test_invalid_configuration_is_rejected[kwargs3] PASSED                                        [ 80%]
tests/test_r2d.py::test_invalid_configuration_is_rejected[kwargs4] PASSED                                        [ 81%]
tests/test_r2d.py::test_invalid_configuration_is_rejected[kwargs5] PASSED                                        [ 81%]
tests/test_r2d.py::test_chip_start_skips_cyclic_prefix PASSED                                                    [ 82%]
tests/test_r2d.py::test_waveform_length_and_padding PASSED                                                       [ 82%]
tests/test_r2d.py::test_envelope_follows_the_chips PASSED                                                        [ 83%]
tests/test_r2d.py::test_waveform_occupies_only_the_allocated_subcarriers PASSED                                  [ 83%]
tests/test_r2d.py::test_cyclic_prefix_copies_the_symbol_tail PASSED                                              [ 83%]
tests/test_r2d.py::test_frame_structure PASSED                                                                   [ 84%]
tests/test_r2d.py::test_round_trip_for_several_chip_rates[1] PASSED                                              [ 84%]
tests/test_r2d.py::test_round_trip_for_several_chip_rates[2] PASSED                                              [ 85%]
tests/test_r2d.py::test_round_trip_for_several_chip_rates[4] PASSED                                              [ 85%]
tests/test_r2d.py::test_round_trip_for_several_chip_rates[8] PASSED                                              [ 85%]
tests/test_r2d.py::test_timing_acquisition_finds_the_frame_start[0] PASSED                                       [ 86%]
tests/test_r2d.py::test_timing_acquisition_finds_the_frame_start[37] PASSED                                      [ 86%]
tests/test_r2d.py::test_timing_acquisition_finds_the_frame_start[300] PASSED                                     [ 87%]
tests/test_r2d.py::test_timing_acquisition_finds_the_frame_start[1234] PASSED                                    [ 87%]
tests/test_r2d.py::test_timing_search_can_be_limited PASSED                                                      [ 88%]
tests/test_r2d.py::test_timing_acquisition_needs_a_full_sync_pattern PASSED                                      [ 88%]
tests/test_r2d.py::test_known_offset_skips_acquisition PASSED                                                    [ 88%]
tests/test_r2d.py::test_manchester_transitions_enable_time_tracking[10000] PASSED                                [ 89%]
tests/test_r2d.py::test_manchester_transitions_enable_time_tracking[20000] PASSED                                [ 89%]
tests/test_r2d.py::test_manchester_transitions_enable_time_tracking[-20000] PASSED                               [ 90%]
tests/test_r2d.py::test_tracking_costs_little_without_clock_offset PASSED                                        [ 90%]
tests/test_r2d.py::test_loop_gain_trades_noise_for_agility PASSED                                                [ 90%]
tests/test_r2d.py::test_ber_improves_with_snr PASSED                                                             [ 91%]
tests/test_r2d.py::test_noise_only_input_fails_the_crc PASSED                                                    [ 91%]
tests/test_workflow.py::test_every_device_in_coverage_is_served PASSED                                           [ 92%]
tests/test_workflow.py::test_devices_beyond_the_forward_link_are_not_served PASSED                               [ 92%]
tests/test_workflow.py::test_stages_are_passed_in_order PASSED                                                   [ 92%]
tests/test_workflow.py::test_run_is_reproducible_for_a_given_seed PASSED                                         [ 93%]
tests/test_workflow.py::test_data_is_segmented_to_the_requested_size PASSED                                      [ 93%]
tests/test_workflow.py::test_low_snr_causes_reader_triggered_retransmissions PASSED                              [ 94%]
tests/test_workflow.py::test_block_repetition_removes_the_retransmissions PASSED                                 [ 94%]
tests/test_workflow.py::test_bpsk_data_transfer PASSED                                                           [ 95%]
tests/test_workflow.py::test_reader_limits_segments_to_the_accumulated_energy PASSED                             [ 95%]
tests/test_workflow.py::test_device_without_enough_energy_for_any_segment_delivers_nothing PASSED                [ 95%]
tests/test_workflow.py::test_device_c_is_unavailable_on_rf_energy_alone PASSED                                   [ 96%]
tests/test_workflow.py::test_device_c_works_with_an_additional_energy_source PASSED                              [ 96%]
tests/test_workflow.py::test_topology_and_scenario_change_the_coverage PASSED                                    [ 97%]
tests/test_workflow.py::test_empty_area PASSED                                                                   [ 97%]
tests/test_workflow.py::test_summary_reports_every_stage PASSED                                                  [ 97%]
tests/test_workflow.py::test_paging_bits_carry_transaction_and_occasions PASSED                                  [ 98%]
tests/test_workflow.py::test_on_air_bits_counts_preamble_coding_and_repetition PASSED                            [ 98%]
tests/test_workflow.py::test_affordable_segment_is_capped_by_the_reader_and_by_energy PASSED                     [ 99%]
tests/test_workflow.py::test_unknown_device_type_is_rejected PASSED                                              [ 99%]
tests/test_workflow.py::test_distances_respect_the_configured_area PASSED                                        [100%]

================================================= slowest 10 durations =================================================
2.11s call     tests/test_cli.py::test_module_entry_point_runs
1.99s setup    tests/test_cli.py::test_default_run_prints_every_section[BER, Manchester-OOK backscatter (peak chip SNR)]
1.90s call     tests/test_cli.py::test_deployment_options_change_the_link_budget
1.88s call     tests/test_cli.py::test_reader_power_and_frequency_options
0.50s call     tests/test_r2d.py::test_ber_improves_with_snr
0.34s call     tests/test_workflow.py::test_reader_limits_segments_to_the_accumulated_energy
0.33s call     tests/test_phy.py::test_each_doubling_of_repetitions_gains_about_3db
0.29s call     tests/test_workflow.py::test_data_is_segmented_to_the_requested_size
0.23s call     tests/test_workflow.py::test_low_snr_causes_reader_triggered_retransmissions
0.20s call     tests/test_workflow.py::test_topology_and_scenario_change_the_coverage
================================================= 242 passed in 13.37s =================================================
```

## Command-line demonstration output

Command: `ambient-iot` (equivalently `python -m ambient_iot`), default options, seed 1.

```
BER, Manchester-OOK backscatter (peak chip SNR)
 SNR dB    coh sim  coh theory    env sim  env theory
      0   1.59e-01    1.59e-01   3.02e-01    3.03e-01
      2   1.03e-01    1.04e-01   2.28e-01    2.26e-01
      4   5.64e-02    5.65e-02   1.43e-01    1.42e-01
      6   2.26e-02    2.30e-02   6.81e-02    6.83e-02
      8   5.94e-03    6.00e-03   2.16e-02    2.13e-02
     10   7.40e-04    7.83e-04   3.70e-03    3.37e-03
     12   4.50e-05    3.43e-05   1.20e-04    1.81e-04
     14   0.00e+00    2.70e-07   0.00e+00    1.76e-06

Packet: 120 bits (96 payload + preamble + CRC16) at 12 dB -> CRC OK

Link budget @ 900 MHz, Ptx 30 dBm
  Device A (passive)         monostatic range    21.1 m (powering 21.1 m, backscatter 105.5 m)
  Device B (energy storage)  monostatic range   105.5 m (powering 132.9 m, backscatter 105.5 m)
  Bistatic, activator 5 m from device B: reader up to 2224.6 m

D2R (PDRCH) uncoded BER, Manchester-BPSK, coherent (peak chip SNR)
 SNR dB        sim      theory  OOK theory
     -4   1.04e-01    1.03e-01    2.64e-01
     -2   5.58e-02    5.61e-02    2.14e-01
      0   2.32e-02    2.28e-02    1.59e-01
      2   5.96e-03    5.90e-03    1.04e-01
      4   7.30e-04    7.63e-04    5.65e-02
      6   2.50e-05    3.30e-05    2.30e-02

D2R (PDRCH) BLER, 96-bit payload + CRC16, LTE convolutional code, coherent OOK
 SNR dB   uncoded  coded x1  coded x2  coded x4   (xR = block repetitions)
     -6     1.000     1.000     0.930     0.060
     -4     1.000     0.990     0.320     0.000
     -2     1.000     0.730     0.000     0.000
      0     1.000     0.050     0.000     0.000
      2     1.000     0.000     0.000     0.000

R2D (PRDCH) OFDM-based OOK, 4 chips per OFDM symbol, envelope detector
  32-bit frame at 10 dB, unknown delay, 1 % clock offset -> CRC OK
  SFO      0 ppm: BER 0.0e+00 with Manchester time tracking, 0.0e+00 without
  SFO  10000 ppm: BER 0.0e+00 with Manchester time tracking, 5.1e-01 without
  SFO  20000 ppm: BER 0.0e+00 with Manchester time tracking, 5.4e-01 without

Device types 1 / 2a / 2b / C @ 900 MHz, reader 30 dBm
  topology 1: base station (gNB) is the reader; scenario D1: indoor devices, indoor base station
  Device 1  backscatter               monostatic range     21.1 m (forward 21.1 m, D2R 105.5 m)
  Device 2a backscatter + amplifier   monostatic range    132.9 m (forward 132.9 m, D2R 187.5 m)
  Device 2b active, -10 dBm           monostatic range    665.8 m (forward 665.8 m, D2R 3333.1 m)
  Device C  active, 5 dBm             monostatic range    665.8 m (forward 665.8 m, D2R 18743.6 m)

Energy harvesting, RF only, 5 m from the reader (incident -7.5 dBm, harvested 53.2 uW)
  Device 1   peak load        1 uW  available 100.000%  always ON
  Device 2a  peak load      500 uW  available  10.640%  ON 9.0 ms, then OFF 75.2 ms
  Device 2b  peak load      500 uW  available  10.640%  ON 9.0 ms, then OFF 75.2 ms
  Device C   peak load    10000 uW  available   0.532%  ON 0.4 ms, then OFF 75.2 ms

Inventory workflow: 20 devices of type 1 within 31.6 m, 12-byte data in segments of up to 8 bytes
  powered by the forward link    13 / 20
  ON when paged                  13 / 20
  decoded paging (PRDCH)         13 / 20
  identified by random access    13 / 20  (4 rounds, 28 occasions, 4 collisions)
  data delivered (PDRCH)         13 / 20  (26 D2R transmissions)
```
