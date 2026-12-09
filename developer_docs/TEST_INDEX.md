# Указатель тестов

Снимок деклараций Python на 09.12.2026. Это каталог, не новый отчёт о запуске. Число методов AST может отличаться от числа выполняемых unittest. Команды и уровни: [TESTING.md](TESTING.md).

## Обязательный набор stabilize.py

24 модуля; последний полный прогон 0.15.22 — 210 тестов.

- `test_dxf_topology`
- `test_loop_repair`
- `test_contained_duplicates`
- `test_geometry_guard`
- `test_alpha_progress_native`
- `test_alpha_zero_separation`
- `test_alpha_capture_native`
- `test_alpha_quarantine_native`
- `test_alpha_short_repair`
- `test_alpha_path_prepare`
- `test_alpha_worker`
- `test_alpha_export_review`
- `test_cutting_profiles`
- `test_alpha_diagnostics`
- `test_alpha_installer`
- `test_alpha_workspace`
- `test_native_updates`
- `test_release_publication`
- `test_corel_contours`
- `test_corel_route`
- `test_corel_closed_route`
- `test_corel_continuous`
- `test_corel_network_route`
- `test_stabilization`

## Все публичные тестовые модули

### [test_alpha_capture_native.py](../test_alpha_capture_native.py)

Входит в обязательный набор.

`NativeCaptureTests`:

- `test_delayed_activation_restores_page_and_rejects_wrong_document`

### [test_alpha_diagnostics.py](../test_alpha_diagnostics.py)

Входит в обязательный набор.

`AlphaDiagnosticTests`:

- `test_alpha_validation_is_not_truncated_at_1000_marks`
- `test_narrow_spike_is_reported_where_standard_crossing_test_has_no_crossing`
- `test_normal_corner_is_not_spike`
- `test_known_errors_are_all_detected`
- `test_open_engraving_is_allowed`
- `test_internal_gap`
- `test_zero_length_is_not_lost_before_optimization`
- `test_isolated_zero_and_closed_bezier_loop_are_not_confused`
- `test_near_marks_group_without_losing_errors_or_chaining`
- `test_different_layers_and_distant_points_stay_separate`
- `test_cross_layer_matches_are_not_duplicates`
- `test_plan_moves_only_extra_whole_objects_in_same_layer`
- `test_plan_extracts_only_repeated_subpath`
- `test_short_segment_and_zero_are_distinct`

### [test_alpha_export_review.py](../test_alpha_export_review.py)

Входит в обязательный набор.

`SingleExportReviewTests`:

- `test_one_review_includes_source_and_dxf_and_approval_does_not_recalculate`
- `test_changed_packet_cannot_publish_approved_result`
- `test_changed_draft_cannot_publish_approved_result`
- `test_cancel_after_review_preserves_existing_dxf`

`ArcFallbackTests`:

- `test_successful_contour_keeps_its_precision_when_other_contour_retries`
- `test_retry_refines_affected_arcs_and_preserves_color`
- `test_refines_precision_without_flattening_whole_contours`
- `test_lines_are_only_last_resort_and_unaffected_arcs_remain`
- `test_persistent_defect_still_blocks_publication`
- `test_unfinished_check_cannot_be_reported_clean`
- `test_unverified_loop_repair_is_not_presented_as_verified`

### [test_alpha_film_layers.py](../test_alpha_film_layers.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`FilmLayerTests`:

- `test_known_colours_and_unknown_do_not_guess_material`
- `test_process_layers_and_existing_names_are_preserved`
- `test_existing_dxf_retains_geometry_properties_and_entity_count`
- `test_colliding_material_name_is_rejected`
- `test_single_film_colour_on_a_design_layer_becomes_cut_out`
- `test_multiple_unknown_colours_are_split_across_source_layers`
- `test_technical_colours_do_not_trigger_splitting`
- `test_already_assigned_film_counts_as_a_colour`
- `test_dxf_case_insensitive_material_colour_conflict_is_rejected`
- `test_postcheck_detects_duplicate_created_by_colour_layer_merge`
- `test_open_design_path_is_reported_after_routing_to_cut_out`
- `test_worker_export_round_trip_four_layers_once_each`
- `test_designer_help_contains_the_material_table`

### [test_alpha_installer.py](../test_alpha_installer.py)

Входит в обязательный набор.

`AlphaInstallerTests`:

- `test_running_corel_blocks_all_writes`
- `test_install_is_separate_and_has_backup`
- `test_commit_failure_rolls_back_workspaces_and_alpha_runtime`
- `test_alpha_upgrade_replaces_runtime_and_archives_macro`

### [test_alpha_path_prepare.py](../test_alpha_path_prepare.py)

Входит в обязательный набор.

`PathPreparationTests`:

- `test_join_preserves_every_source_point_and_reverses`
- `test_cycle_and_short_line_not_closed`
- `test_ambiguous_tip_does_not_choose_neighbor`
- `test_exclusions_layers_and_appearance_do_not_join`
- `test_route_preserves_geometry_and_orders_holes`
- `test_backtracking_seam_does_not_undo_other_joins_in_chain`
- `test_residual_pairs_have_explicit_color_reason`
- `test_completed_chain_has_no_remaining_joinable_tips`
- `test_invalid_join_budget`
- `test_worker_join_and_fitting_are_actual_output_geometry`
- `test_new_bridge_intersection_is_rejected`
- `test_bad_component_does_not_cancel_safe_components`
- `test_source_crossing_cannot_become_a_self_crossing_chain`
- `test_loop_detaches_only_crossing_member_preserving_safe_chain_seams`
- `test_preview_cleans_without_touching_input`
- `test_clean_export_needs_no_review`

### [test_alpha_progress_native.py](../test_alpha_progress_native.py)

Входит в обязательный набор.

`NativeProgressTests`:

- `test_native_host_filter_cannot_stall_wpf_queue`
- `test_cold_launch_returns_to_native_host_cancels_and_repeats`
- `test_progress_confirmation_cancellation_and_results`

### [test_alpha_quarantine_native.py](../test_alpha_quarantine_native.py)

Входит в обязательный набор.

`NativeQuarantineTests`:

- `test_real_panel_whole_partial_and_validation`

### [test_alpha_short_repair.py](../test_alpha_short_repair.py)

Входит в обязательный набор.

`ShortRepairTests`:

- `test_straight_bound_endpoints_and_input_unchanged`
- `test_cubic_bound_and_tangent`
- `test_new_crossing_rejects_entire_batch`
- `test_same_count_at_a_new_location_is_rejected`
- `test_info_hash_locked_and_short_cubic_are_manual`
- `test_selected_closed_and_adjacent_edges`
- `test_worker_preview_never_exports`
- `test_cancel`

### [test_alpha_worker.py](../test_alpha_worker.py)

Входит в обязательный набор.

`AlphaWorkerTests`:

- `test_export_and_backup_preserve_old_bytes`
- `test_stage_identifiers_survive_fast_transitions`
- `test_check_does_not_write_dxf`
- `test_mixed_contour_colors_and_assigned_layer_color_survive`
- `test_uniform_stroke_layer_color_and_override`
- `test_invalid_colors_are_rejected`
- `test_duplicate_requires_confirmation`
- `test_cancel_preserves_existing_dxf`
- `test_incomplete_audit_is_not_reported_as_user_cancellation`
- `test_packet_rejects_invalid_units_and_nonfinite_points`
- `test_beta_output_cannot_be_overwritten`
- `test_native_beta_uses_source_dxf_name_with_backup`
- `test_native_beta_cannot_overwrite_unrelated_name`
- `test_frozen_worker_has_no_com_connection`

### [test_alpha_workspace.py](../test_alpha_workspace.py)

Входит в обязательный набор.

`AlphaWorkspaceTests`:

- `test_fresh_workspace_is_registered_and_idempotent`
- `test_beta_definitions_are_preserved_byte_for_byte`
- `test_assembly_path_is_xml_escaped`
- `test_missing_docking_anchor_fails_without_result`
- `test_legacy_vba_toolbar_is_replaced_by_single_native_beta`

### [test_alpha_zero_separation.py](../test_alpha_zero_separation.py)

Входит в обязательный набор.

`ZeroSeparationTests`:

- `test_exact_zero_removed_without_changing_other_segments_or_closure`
- `test_real_short_line_and_closed_bezier_loop_are_retained`
- `test_excluded_layers_and_unrepairable_shapes_are_untouched`
- `test_whole_zero_subpath_and_subpath_indexes`
- `test_broken_path_is_not_silently_repaired`
- `test_zero_preparation_does_not_publish_before_native_transfer`
- `test_optimization_preview_removes_zeros_only_in_working_copy`

`ZeroExportProposalTests`:

- `test_export_proposal_is_staged_and_one_approval_publishes_exact_draft`

### [test_contained_duplicates.py](../test_contained_duplicates.py)

Входит в обязательный набор.

`ContainedDuplicateTest`:

- `test_whole_trimmed_open_path_can_be_removed`
- `test_partial_overlap_with_unique_tail_is_not_removed`
- `test_no_machining_tolerance_or_cross_layer_matching`
- `test_closed_hole_not_removed`

### [test_corel_audit.py](../test_corel_audit.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`AuditTests`:

- `test_open_end_join_is_not_crossing`
- `test_each_layer_has_independent_limit`
- `test_unlimited_findings_preserve_more_than_1000_crossings`
- `test_results_follow_category_order`
- `test_rectangle_no_false_intersections`
- `test_crossing_location`
- `test_backtrack_detected_even_adjacent`
- `test_bowtie_self_intersection`
- `test_layers_always_separate`
- `test_tolerance_changes_curve_resolution`
- `test_invalid_tolerance`
- `test_cancel_and_progress`
- `test_zero_and_open`
- `test_ambiguous_join_is_blocked`
- `test_unique_chain_allowed`

### [test_corel_check_summary.py](../test_corel_check_summary.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`CheckSummaryTests`:

- `test_success_includes_scope`
- `test_incomplete_empty_or_skipped_never_claim_success`
- `test_issues_reported`

### [test_corel_closed_route.py](../test_corel_closed_route.py)

Входит в обязательный набор.

`ClosedRouteTests`:

- `test_matches_exhaustive_search`
- `test_reversal_preserves_bezier`
- `test_one_open_curve_gets_closing_segment`

### [test_corel_continuous.py](../test_corel_continuous.py)

Входит в обязательный набор.

`ContinuousTests`:

- `test_progress_preserves_geometry_and_can_cancel`
- `test_unchanged_vectors_ignore_direction_and_order`
- `test_unchanged_closed_start_point`
- `test_tail_first_one_open`
- `test_four_ends_need_two_vectors`
- `test_eight_ends_need_four`
- `test_gap_tolerance`
- `test_disconnected`
- `test_two_close_parts_join`
- `test_bezier_crossing`
- `test_no_cross_layer`
- `test_summary`
- `test_duplicate_bezier_rejected`
- `test_single_bezier_near_closed`
- `test_many_odd_nodes_no_size_limit`
- `test_corel_precision_no_new_zero_edges`
- `test_connector_rounded_outside_tolerance_is_rejected`

### [test_corel_contours.py](../test_corel_contours.py)

Входит в обязательный набор.

`ContourTests`:

- `test_closed_rectangle_is_one_closed_entity`
- `test_arc_bulges_keep_direction`
- `test_open_stays_open_and_preserves_endpoints`
- `test_gap_is_not_automatically_closed`
- `test_process_layers`

### [test_corel_duplicates.py](../test_corel_duplicates.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`DuplicateTests`:

- `test_quarantine_preserves_scope_and_removes_only_copies`
- `test_cancel_before_transfer_does_not_move`
- `test_transfer_failure_stops_before_further_checks`
- `test_reverse_and_rotated_start`
- `test_cross_layer_and_nearby_not_exact`
- `test_partial_subpath_is_not_moved_as_whole_object`
- `test_repeated_subpath_inside_combined_object`
- `test_partial_duplicates_never_cross_layers`
- `test_subpath_order_and_bezier_direction`
- `test_rotation_matches_exhaustive_reference`
- `test_service_layers_excluded`
- `test_dense_labels_do_not_overlap`

### [test_corel_error_report.py](../test_corel_error_report.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`ErrorReportTests`:

- `test_named_report_beside_drawing_contains_error_and_operations`
- `test_unwritable_drawing_folder_falls_back_to_job`
- `test_failed_report_does_not_hide_original_error`

### [test_corel_export.py](../test_corel_export.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`CorelExportTests`:

- `test_shared_check_skips_second_vector_audit_but_keeps_conversion_validation`
- `test_progress_labels_are_readable`
- `test_geometry_errors_never_publish`
- `test_open_contour_exports_unchanged_with_warning`
- `test_warning_confirmation_and_incomplete_check`
- `test_unicode_request_and_scope`
- `test_unsaved_destination`
- `test_reject_bad_scope`
- `test_failed_conversion_does_not_publish`

### [test_corel_export_panel.py](../test_corel_export_panel.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`InlineExportTests`:

- `test_success_is_logged_inline_without_toplevel`
- `test_inspection_allowed_only_when_idle_or_waiting_for_confirmation`
- `test_shared_preflight_delivers_results_before_conversion`
- `test_cancel_preflight_does_not_prepare_or_convert`
- `test_blocked_preflight_returns_to_populated_check_without_conversion`
- `test_warning_refusal_returns_to_check`
- `test_warning_acceptance`
- `test_cancellation_while_waiting_for_confirmation`
- `test_blocked_geometry_is_logged`
- `test_preparation_failure_releases_lock`
- `test_async_preparation_keeps_ui_responsive_and_converts_when_ready`
- `test_cancel_during_async_preparation_never_starts_conversion`
- `test_async_preparation_error_releases_lock_and_allows_retry`
- `test_export_failure_is_available_for_email_with_original_trace`
- `test_preparation_failure_preserves_worker_trace_for_email`

### [test_corel_focus.py](../test_corel_focus.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`FocusTests`:

- `test_only_issue_objects_are_read_and_selected`
- `test_changed_or_deleted_or_hidden_object_does_not_zoom`
- `test_unrelated_object_is_not_read`

### [test_corel_hotkeys.py](../test_corel_hotkeys.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`HotkeyTests`:

- `test_numlock_does_not_turn_ctrl_into_alt`
- `test_conflict_and_caption`
- `test_change_one_key_only_and_preserve_context`
- `test_stale_confirmation_rejected`
- `test_prefix_not_free`
- `test_missing_table_rejected`
- `test_running_corel_blocks_writes`
- `test_closed_write_has_backup`

### [test_corel_installer.py](../test_corel_installer.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`InstallerTests`:

- `test_preserves_other_entries_and_is_idempotent`
- `test_reinstall_preserves_user_toolbar_position`
- `test_missing_anchor_fails_without_result`
- `test_reinstall_migrates_shortcut_command_id`
- `test_corel_self_closed_tags_survive_reinstall`
- `test_running_corel_blocks_all_writes`
- `test_failure_rolls_back_original_files`

### [test_corel_join_progress.py](../test_corel_join_progress.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`JoinProgressTests`:

- `test_create_and_replace_progress`
- `test_ordering_does_not_move_results_between_layers`
- `test_failure_reports_rollback`
- `test_validation_reports_objects`
- `test_service_layers_ignored_in_snapshot_and_join`

### [test_corel_layer_selection.py](../test_corel_layer_selection.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`LayerSelectionTests`:

- `test_issue_colors_are_distinct_and_readable_on_white`
- `test_complete_check_replaces_marks_even_if_empty`
- `test_incomplete_check_preserves_marks`
- `test_cancelled_check_preserves_marks`
- `test_technical_layer_filter`
- `test_technical_geometry_is_not_read`
- `test_hidden_objects_and_hidden_groups_are_not_checked`
- `test_legend_draws_all_kinds`
- `test_unchecked_layers_not_read`
- `test_selection_intersects_checked_layers`
- `test_no_checked_layers_returns_no_contours`
- `test_info_and_markers_still_excluded`

### [test_corel_layer_workflows.py](../test_corel_layer_workflows.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`LayerWorkflows`:

- `test_completed_layers_survive_cancellation`
- `test_separate_layers_never_join_even_at_identical_coordinates`
- `test_duplicates_added_after_preview_block_apply`
- `test_each_layer_reports_zero_issues`

### [test_corel_network_route.py](../test_corel_network_route.py)

Входит в обязательный набор.

`NetworkRouteTests`:

- `test_crossing_dead_ends_require_return`
- `test_diagonal_has_minimum_repeat`
- `test_gap_respects_tolerance`
- `test_disconnected_components_stay_separate`
- `test_endpoint_to_middle_within_tolerance`
- `test_bezier_split_preserves_geometry`
- `test_rejects_layers_and_overlap`
- `test_endpoint_on_bezier_interior`

### [test_corel_performance.py](../test_corel_performance.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`RedrawTests`:

- `test_redraw_is_restored_on_success_and_error`

### [test_corel_real_geometry.py](../test_corel_real_geometry.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`RealGeometryTests`:

- `test_repeated_hole_inside_compound_is_duplicate_not_overlap`
- `test_identical_vectors_on_independent_layers_are_not_duplicates`
- `test_actual_same_layer_crossing_is_not_hidden`

### [test_corel_report_dialog.py](../test_corel_report_dialog.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`ReportWindowTests`:

- `test_success_disables_repeat_button_only_after_actual_sender_reply`
- `test_failure_preserves_report_and_allows_retry`
- `test_opening_or_closing_report_never_sends_it`

### [test_corel_route.py](../test_corel_route.py)

Входит в обязательный набор.

`RouteTests`:

- `test_shorter_order_preserves_direction`
- `test_inner_before_outer`
- `test_zero_one_and_equal_bounds`
- `test_join_is_not_closure`
- `test_working_drawing_distance_summary`

### [test_corel_setup_checks.py](../test_corel_setup_checks.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`SetupChecksTests`:

- `test_x64_accepted`
- `test_x86_rejected`
- `test_missing_packages_rejected`
- `test_tampered_signature_rejected`
- `test_unknown_signer_rejected`
- `test_valid_signature_accepted`
- `test_probe_does_not_touch_running_corel`
- `test_probe_verifies_macro_and_closes_only_empty_instance`
- `test_open_document_never_closed`
- `test_missing_vba_classified`

### [test_corel_setup_report.py](../test_corel_setup_report.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`SetupReportTests`:

- `test_prerequisite_failure_survives_temporary_probe_folder_removal`
- `test_hresult_and_full_exception_are_recorded`
- `test_redacts_paths_and_secrets`
- `test_local_zip_contains_only_diagnostic_files`
- `test_no_network_during_report_collection`
- `test_send_contains_full_report_and_no_smtp_credentials`
- `test_http_success_with_false_body_is_not_marked_sent`
- `test_timeout_retains_report_and_does_not_claim_delivery`
- `test_missing_form_key_retains_report_without_network`
- `test_confirmed_report_not_resent_but_new_failure_can_be_sent`
- `test_unwritable_log_does_not_abort_installer`
- `test_system_contains_no_username_hostname_or_environment_dump`
- `test_msi_failure_codes_without_property_or_license_dump`
- `test_default_unwritable_folder_falls_back_to_temp`

### [test_corel_setup_retry.py](../test_corel_setup_retry.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`ShutdownTests`:

- `test_reopened_corel_restarts_shutdown_wait`
- `test_cancel_stops_wait_without_touching_corel`
- `test_closing_corel_continues_in_original_window`
- `test_cancel_then_retry_in_original_window`
- `test_failed_probe_then_retry_in_original_window`
- `test_launch_failure_keeps_window_and_retry_does_not_reinstall`

`DetectionTests`:

- `test_single_version_without_running_corel`
- `test_running_2024_preferred_over_installed_2026`
- `test_newest_version_when_corel_is_closed`
- `test_multiple_running_versions_require_selection`
- `test_unknown_running_process_requires_selection`
- `test_unsupported_versions_do_not_start_installation`
- `test_invalid_64_bit_installation_is_skipped`

`LaunchTests`:

- `test_corel_does_not_inherit_temporary_installer_libraries`
- `test_dll_path_restored_when_launch_fails`

### [test_corel_shared_check.py](../test_corel_shared_check.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`SharedCheckTests`:

- `test_export_and_inspection_reuse_same_audit`
- `test_geometry_addition_parameters_scope_and_skips_invalidate`
- `test_incomplete_and_cancelled_checks_are_not_reused`

### [test_corel_snapshot_visibility.py](../test_corel_snapshot_visibility.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`SnapshotVisibilityTests`:

- `test_hidden_info_is_omitted_and_original_selection_restored`
- `test_visible_locked_object_is_not_silently_omitted`
- `test_all_hidden_objects_give_clear_error`

### [test_corel_startup.py](../test_corel_startup.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`StartupTests`:

- `test_real_recovery_child_waits_for_old_process_and_mutex`
- `test_ready_window_is_not_restarted_during_later_operations`
- `test_hung_startup_times_out_once_and_late_ready_cannot_hide_it`
- `test_retry_preserves_tab_and_waits_for_old_pid`
- `test_first_timeout_retries_only_plugin_without_closing_corel`
- `test_second_timeout_reports_error_instead_of_retry_loop`
- `test_waiter_does_not_continue_before_previous_process_exits`
- `test_actual_hung_child_exits_and_releases_its_single_instance_mutex`

### [test_corel_text_export.py](../test_corel_text_export.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`TextExportTests`:

- `test_changing_text_to_unsupported_object_invalidates_cached_check`
- `test_snapshot_restores_saved_document_identity_even_on_failure`
- `test_only_text_may_wait_for_export_copy_validation`
- `test_incomplete_or_zero_source_still_blocks`
- `test_text_classification_does_not_accept_powerclip_or_bitmap`
- `test_outline_audit_cannot_be_replaced_by_clean_source_audit`
- `test_outline_intersections_require_confirmation`

### [test_corel_ui.py](../test_corel_ui.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`BetaUiTests`:

- `test_logs_remove_sensitive_lines`
- `test_issue_colors_readable_in_both_themes`

### [test_corel_updates.py](../test_corel_updates.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`UpdateTests`:

- `test_automatic_check_is_silent_offline`
- `test_automatic_check_is_silent_when_current`
- `test_automatic_check_offers_newer_release`
- `test_beta_discovers_prereleases`
- `test_local_stage`
- `test_corrupt_installer_rejected`
- `test_path_traversal_rejected`
- `test_downgrade_not_offered`
- `test_github_offline_falls_back`
- `test_github_uses_public_assets_without_api`
- `test_github_changed_manifest_rejected`

### [test_corel_versions.py](../test_corel_versions.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`VersionTests`:

- `test_sparse_2026_workspace_keeps_base_ui_and_adds_commands`
- `test_installed_tools_connect_to_their_own_version`
- `test_wrong_version_is_rejected`
- `test_development_launch_refuses_ambiguous_running_versions`
- `test_probe_uses_selected_version_and_reports_actual_folders`
- `test_installer_isolates_versions_and_writes_runtime_target`
- `test_new_corel_cannot_receive_legacy_2024_only_update`

### [test_cutting_profiles.py](../test_cutting_profiles.py)

Входит в обязательный набор.

`CuttingProfileTests`:

- `test_strict_one_mm_boundary`
- `test_long_thin_geometry_is_retained`
- `test_short_segment_in_large_part_is_retained`
- `test_only_small_compound_subpath_is_relocated`
- `test_excluded_layers_and_disabled_separation`
- `test_exact_cubic_bounds`
- `test_profile_totals_and_invalid_mode`
- `test_preparation_blocks_export_until_host_relocation`
- `test_info_and_hash_excluded_from_diagnostics_but_exported`
- `test_profiles_write_expected_arcs_and_postcheck`
- `test_new_post_optimization_intersection_blocks_publication`
- `test_internal_gap_still_blocks_export`
- `test_source_confirmation_does_not_bypass_new_dxf_warning`

### [test_dxf_topology.py](../test_dxf_topology.py)

Входит в обязательный набор.

`DxfTopologyTests`:

- `test_existing_engraving_vertex_incidence_is_one_contact_not_many_spans`
- `test_exact_cubic_line_self_crossing_below_flattening_error`
- `test_exact_written_check_finds_nonadjacent_arc_line_loop`
- `test_open_flag_with_repeated_start_has_no_false_loop`
- `test_midpoint_fit_creates_return_loop_but_tangent_fit_does_not`
- `test_mirror_translation_and_reversal_preserve_safe_cusp`
- `test_capture_rounding_of_return_controls_does_not_create_loop`
- `test_constrained_circle_retains_endpoint_tangent`
- `test_information_layer_excluded`
- `test_two_arc_closed_lens_has_two_normal_shared_endpoints`

### [test_geometry_guard.py](../test_geometry_guard.py)

Входит в обязательный набор.

`GeometryGuardTests`:

- `test_rounding_contact_bound_does_not_hide_a_crossing_farther_along_tip`
- `test_writer_refines_a_curve_when_coarse_source_audit_masks_a_tip_gap`
- `test_exact_source_branch_contact_missed_by_coarse_flattening`
- `test_source_contact_proof_does_not_excuse_new_extension`
- `test_source_contact_keeps_original_reference_across_stages`
- `test_joined_branch_uses_unchanged_source_parts_and_retained_tip`
- `test_certified_contact_does_not_excuse_a_second_output_crossing`
- `test_branch_exception_never_applies_to_self_crossing_or_cutting`
- `test_branch_exception_requires_open_tip_on_same_layer`
- `test_bad_contour_reverted_safe_reduction_kept`
- `test_removed_hole_restored_even_in_compound_shape`
- `test_collapsed_closed_hole_restored`
- `test_nesting_change_without_intersection_restores_only_changed_path`
- `test_opening_a_closed_contour_is_rejected`
- `test_same_location_old_defect_on_other_object_cannot_mask_new`
- `test_defect_identifies_only_its_subpaths_in_compound_object`
- `test_existing_defect_keeps_ownership_after_legitimate_join`
- `test_duplicate_defects_match_one_to_one`
- `test_existing_overlap_resampling_is_not_a_new_defect`
- `test_overlap_extension_and_other_subpath_are_rejected`
- `test_overlap_gap_not_masked_by_matching_endpoints`
- `test_crossing_on_old_overlap_is_inherited_but_new_crossing_is_rejected`
- `test_rounded_subarc_requires_exact_overlap_anchor_and_full_control_match`
- `test_concave_bbox_does_not_count_as_nesting`
- `test_excluded_information_layers_not_guarded`
- `test_nesting_does_not_depend_on_other_operation_layers`
- `test_actual_dxf_open_flag_blocks_replacement`
- `test_cancel_never_accepts_incomplete_check`

### [test_loop_repair.py](../test_loop_repair.py)

Входит в обязательный набор.

`LoopRepairTest`:

- `test_exact_cubic_root_and_outer_tails`
- `test_adjacent_halves_have_same_repair`
- `test_closed_hole_and_excluded_layers_untouched`
- `test_separate_intersecting_contours_not_trimmed`
- `test_export_requires_one_review_before_replacing_previous_file`

### [test_native_updates.py](../test_native_updates.py)

Входит в обязательный набор.

`NativeUpdateTests`:

- `test_version_order_and_current`
- `test_invalid_manifest_and_product_are_rejected`
- `test_shared_fallback_when_network_is_offline`
- `test_highest_version_across_both_sources`
- `test_stage_verifies_real_bytes_and_rejects_corruption`
- `test_changed_manifest_and_arbitrary_remote_are_rejected`
- `test_both_sources_unavailable_give_clear_error`

### [test_near_duplicates.py](../test_near_duplicates.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`NearDuplicateTests`:

- `test_same_shape_reversed_and_rotated_start`
- `test_large_coordinates_do_not_change_result`
- `test_cross_layers_info_hash_and_open_paths_are_retained`
- `test_exact_duplicates_remain_the_exact_stage_responsibility`
- `test_threshold_and_relative_bound`
- `test_different_size_or_shape_is_never_removed`
- `test_no_transitive_chaining`
- `test_partial_compound_keeps_other_subpaths`
- `test_disabled`
- `test_export_waits_for_native_relocation`

### [test_release_publication.py](../test_release_publication.py)

Входит в обязательный набор.

`ReleasePublicationTests`:

- `test_local_commits_push_and_channel_fast_forward_exclude_private_files`
- `test_shared_channel_advances_only_after_verified_bytes`
- `test_corrupt_same_version_does_not_replace_manifest`
- `test_shared_channel_cannot_be_downgraded`
- `test_source_allowlist_excludes_production_data_and_builds`
- `test_redirect_strips_github_credential_on_other_host`

### [test_save_cloud_files.py](../test_save_cloud_files.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`CloudPublicationTests`:

- `test_existing_file_is_preserved_without_reading_it`
- `test_failed_commit_restores_old_file`
- `test_failed_rollback_reports_preserved_old_file_location`

### [test_save_long_paths.py](../test_save_long_paths.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`LongPublicationTests`:

- `test_long_cyrillic_path_preserves_old_dxf_and_publishes_new`
- `test_backup_failure_does_not_replace_existing_dxf`

### [test_stabilization.py](../test_stabilization.py)

Входит в обязательный набор.

`StabilizationTests`:

- `test_route_independent_checks_and_real_reduction`
- `test_nested_order_not_just_shortest_distance`
- `test_wrong_reported_distance_fails`
- `test_route_cannot_add_a_cutting_bridge`
- `test_layers_are_independent_operations`
- `test_aspire_path_merge_preserves_all_spans_and_detects_loss`
- `test_aspire_changed_arc_and_duplicate_span_are_rejected`
- `test_native_closed_flag_requires_exact_seam_and_unchanged_spans`
- `test_native_layer_normalization_cannot_merge_distinct_layers`
- `test_release_gate_rejects_stale_incomplete_and_changed_dxf`
- `test_intentional_shared_boundary_requires_confirmation_and_original_geometry`
- `test_native_mixed_contact_requires_measured_intersection_at_open_tip`
- `test_information_layers_do_not_enter_native_geometry_checks`
- `test_native_endpoint_contact_checks_actual_circle_and_line_spans`

### [test_worker_atomic_json.py](../test_worker_atomic_json.py)

Дополнительный/исторический модуль; не включён в 210 тестов обязательного набора.

`AtomicStatusTests`:

- `test_transient_windows_sharing_violation_is_retried`
- `test_permanent_failure_is_bounded_and_preserves_previous_json`

## Скомпилированные C#-хосты

- [test_alpha_capture_native.cs](../test_alpha_capture_native.cs)
- [test_alpha_export_launch_native.cs](../test_alpha_export_launch_native.cs)
- [test_alpha_native_message_pump.cs](../test_alpha_native_message_pump.cs)
- [test_alpha_progress_native.cs](../test_alpha_progress_native.cs)
- [test_alpha_quarantine_native.cs](../test_alpha_quarantine_native.cs)

## Живые исторические сценарии

Скрипты `corel_export/verify_*live*.py` и `verify_*installed*.py` перечислены в [указателе модулей](MODULE_INDEX.md). Многие запускают Corel, создают документы, меняют рабочую среду или устанавливают старую ветку. Они opt-in, не являются обычным безвредным unittest и не заменяют текущую ручную приёмку AlphaPanel.

Всего в этом снимке: 54 Python-модулей и 423 объявленных test-методов. Это не число подтверждённых текущих успешных запусков.
