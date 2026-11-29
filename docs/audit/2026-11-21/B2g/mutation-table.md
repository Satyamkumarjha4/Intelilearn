| ID | Rule | Result | First failing test |
|---|---|---|---|
| M01 | BD-01 Excellent needs MORE than 90% | KILLED | TestBand::test_the_band_is_decided_on_whole_marks[18-20-normal] - As... |
| M02 | BD-01 exactly 30% is Normal (not Fail) | KILLED | TestBand::test_the_band_is_decided_on_whole_marks[6-20-normal] - Ass... |
| M03 | MK-04 MSQ half-right gives full-1 (>= 50%) | KILLED | test_every_combination_is_marked_as_the_spec_says[3-2-1-0] - Asserti... |
| M04 | MK-04 MSQ any wrong option scores 0 | KILLED | test_every_combination_is_marked_as_the_spec_says[2-2-0-1] - Asserti... |
| M05 | MK-05 numerical tolerance bound | KILLED | TestScoring::test_numerical_is_right_within_the_tolerance[3.4-False] |
| M06 | BD-03 passed once means >= 30% | KILLED | TestPolicyFollowups::test_an_earlier_pass_ends_the_foundation_offers |
| M07 | BD-03 no Foundation offer after a pass | KILLED | TestPolicyFollowups::test_an_earlier_pass_ends_the_foundation_offers |
| M08 | BD-04 no Advanced offer to a high rater | KILLED | TestTheWorkedExamplesOnRealAttempts::test_high_excellent - Assertion... |
| M09 | BD-03 a low rater gets the inline note, not the pop-up | KILLED | TestPolicyFollowups::test_a_low_rater_who_fails_gets_the_inline_suggestion |
| M10 | BD-03 an all-blank attempt gets no offer | KILLED | TestPolicyFollowups::test_an_attempt_of_blank_answers_gets_no_offer |
| M11 | ST stage table: a ready lesson never moves | KILLED | TestLessonStage::test_fail_does_not_spoil_a_finished_lesson - Assert... |
| M12 | MK-09 an answered question is locked (server forward-only) | KILLED | TestSaveAnAnswer::test_a_locked_question_cannot_change - Failed: DID... |
| M13 | MK-10 an all-blank attempt is not activity | KILLED | TestALessonTest::test_an_attempt_of_blank_answers_is_not_reported - ... |
| M14 | MK-09 seal() only from in_progress (conditional update) | KILLED | TestSeal::test_sealing_twice_changes_nothing_and_says_the_attempt_is_over |
| M15 | PR-06 attempt 1 free, attempt 2 metered | KILLED | TestStartARetake::test_it_is_created_generating_and_the_question_bank_run_is_queued_with_i |
| M16 | PR-03 a perfect Quick check asks nothing until the choice | KILLED | TestSubmittingTheDiagnostic::test_a_perfect_diagnostic_asks_nothing_at_submit |
| M17 | BD-07 follow-up name suffix starts at (2) | KILLED | TestNames::test_a_name_another_lesson_has_gets_a_suffix_and_that_lesson_is_not_touched |
| M18 | BD-05 a self-rater is placed by stars | KILLED | TestRaterCategories::test_a_self_rated_lesson_is_placed_by_its_stars[1-low] |
| M19 | LS-05 signed media URL: the expiry instant is still valid | SURVIVED |  |
| M20 | MK-09 unknown question ids are refused at submit | KILLED | TestSubmit::test_an_answer_for_an_unknown_question_is_refused_and_nothing_is_sealed |
| M21 | BD-01 bands read the lesson's own thresholds (snapshot) | KILLED | TestBand::test_the_lessons_own_thresholds_are_used - AssertionError:... |
| M22 | BD-02 route: <= 2 right goes to the Basics check | KILLED | TestSubmit::test_the_route_follows_the_lessons_settings[2-prerequisite] |
| M23 | RT-05 deleting a lesson erases its checkpoints and model calls | KILLED | TestDelete::test_erases_the_checkpoints_and_model_calls_before_the_lesson_row_goes |
| M24 | BD-06 a follow-up is not made from a sheets-only lesson | KILLED | TestCreate::test_a_lesson_that_is_only_sheets_has_no_test_and_gets_no_followup[fields0] |
| M25 | BD-06 a follow-up needs a ready parent | KILLED | TestCreate::test_a_parent_that_is_not_ready_makes_nothing - Failed: ... |
| M26 | PR-12 a sheet is never made twice | KILLED | TestRequestExtra::test_a_kind_the_lesson_already_has_is_refused_naming_it |
| M27 | IDOR: a recommendation must be the caller's own attempt | KILLED | TestRecommendation::test_another_learners_attempt_is_refused_with_the_same_message_as_a_mi |
| M28 | IDOR: a run is the caller's own | KILLED | TestRuns::test_another_learners_quiz_run_is_a_404 - assert 200 == 404 |
| M29 | IDOR: a lesson is the caller's own | KILLED | TestDetail::test_another_users_lesson_is_a_404 - assert 200 == 404 |
| M30 | MK-11 the Quick check hides the answers | KILLED | TestQuizzes::test_the_quiz_has_no_answers_or_explanations - assert F... |
| M31 | ST-05 a Stop on a queued/running run only (conditional) | KILLED | TestRuns::test_cancel_stops_an_active_run_once - assert (202 == 202 ... |
| M32 | LV the retake number is the next one | KILLED | TestStartARetake::test_it_is_created_generating_and_the_question_bank_run_is_queued_with_i |
| M33 | BD-01 the displayed trend percent from marks | SURVIVED |  |
| M34 | BD-03 offers read the lesson's own Fail line (snapshot) | KILLED | TestPolicyFollowups::test_the_lessons_own_fail_line_decides_what_a_pass_is |
| M35 | BD-03 only GRADED earlier attempts count as a pass | KILLED | TestPolicyFollowups::test_only_earlier_graded_attempts_count_towards_having_passed |
| M36 | GR-03 a Quick check of only I-dont-know is not activity | KILLED | TestAQuickCheck::test_a_check_of_only_i_dont_know_is_blank_and_not_reported |
| M37 | Trend counts graded attempts only | SURVIVED |  |
| M38 | BD-07 a follow-up of a follow-up does not stack its name | KILLED | TestNames::test_a_follow_up_of_a_follow_up_is_named_for_the_plain_topic[Foundations of Bin |
| M39 | ST-06 only a failed lesson can be retried | KILLED | TestRetry::test_other_stages_cannot_be_retried[awaiting_diagnostic] |
| M40 | ST-06 no Retry while a run is active | KILLED | TestRetry::test_a_retry_already_running_is_refused - Failed: DID NOT... |
| M41 | LS-04 the repair cap (>= limit refuses) | KILLED | TestRequestRepair::test_each_request_counts_against_the_cap_until_it_is_reached |
| M42 | A stale code_version is refused for a repair | KILLED | TestRequestRepair::test_a_stale_code_version_is_refused - Failed: DI... |
| M43 | A restore gives the restored code a new code_version | KILLED | TestRestore::test_the_old_code_comes_back_under_a_new_version_and_the_replaced_code_is_kep |
| M44 | LS-05 media is served with nosniff | SURVIVED |  |
| M45 | Answers are capped at 10,000 characters | KILLED | TestSaveAnAnswer::test_an_unknown_question_or_an_answer_of_the_wrong_shape_is_refused[t1-x |
| M46 | best score: of two equal ones the earlier | SURVIVED |  |
| M47 | A review needs an attempt first | KILLED | TestReview::test_is_refused_before_the_attempt - AttributeError: 'No... |
| M48 | BD recommendation: the attempt must be GRADED | KILLED | TestRecommendation::test_an_attempt_that_is_not_graded_is_refused[generating] |
| M49 | BD-06 a second follow-up of a level is refused | KILLED | TestCreate::test_a_second_request_for_a_level_names_the_lesson_that_exists_and_makes_nothi |
| M50 | MK-08 a mastery lesson has no test | KILLED | TestStartTheFirstAttempt::test_a_lesson_that_is_not_ready_or_has_no_test_is_refused[fields |
| M51 | MK-10 an empty list is a blank answer | KILLED | TestSubmit::test_an_attempt_of_blank_answers_is_stored_scores_zero_and_is_flagged |
| M52 | SSE: a paused run ends the stream with awaiting_input | ERROR rc=137 |  |
| M53 | PR-03 both sheets after a perfect check are asked as 2 | KILLED | TestTheMasteryChoice::test_the_choice_asks_lesson_continue_for_a_perfect_score_with_what_w |
| M54 | PR-02 a self-rated lesson is charged whole (covers all) at the ask | KILLED | TestCreateSelfRated::test_asks_lesson_create_once_for_the_whole_lesson |
| M55 | PR-11 a follow-up covers the whole lesson (settles at ready) | KILLED | TestTheGate::test_it_is_asked_once_before_anything_exists_with_the_level |
| M56 | ST-06 Retry asks the gate again (never free) | KILLED | TestFailureStopAndRetry::test_stop_then_retry_asks_exactly_once_with_resume_for_the_same_a |
| M57 | ST-05 deleting a lesson releases what it held | KILLED | TestDeletingALesson::test_settles_an_open_authorization_as_cancelled |
| M58 | ST-05 Stop releases the hold (effects.on_stopped) | KILLED | TestGradingStops::test_cancelling_a_grading_run_fails_its_submission_and_not_the_lesson |
| M59 | ST-05 an unreachable queue gives the credits back | KILLED | TestGradingStops::test_a_grading_run_that_cannot_be_queued_fails_its_submission |
| M60 | ST-05 rows that could not be created release the hold (create) | SURVIVED |  |
