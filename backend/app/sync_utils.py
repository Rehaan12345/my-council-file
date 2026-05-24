from __future__ import annotations


def compute_files_to_delete(existing_file_numbers: set[str], source_of_truth_file_numbers: set[str]) -> set[str]:
    return existing_file_numbers - source_of_truth_file_numbers
