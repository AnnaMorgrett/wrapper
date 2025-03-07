#!/usr/bin/env python3
import os
import mimetypes
import pathspec
import time

DEBUG = True  # Set to False to disable debug messages

def load_gitignore_lines(directory):
    """
    Reads the .gitignore file in the given directory (if exists).
    - Ignores empty lines and comments.
    - Removes the leading slash from each line (e.g., "/node_modules/" becomes "node_modules/"),
      so that the rule applies to any folder named "node_modules".
    """
    gitignore_file = os.path.join(directory, '.gitignore')
    if os.path.exists(gitignore_file):
        if DEBUG:
            print(f"[DEBUG] Reading .gitignore from: {gitignore_file}")
        lines = []
        with open(gitignore_file, 'r', encoding='utf-8') as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith('#'):
                    continue
                # Remove a leading '/' if present
                if line.startswith('/'):
                    line = line[1:]
                lines.append(line)
        if DEBUG and lines:
            print("[DEBUG] Processed .gitignore patterns:", lines)
        return lines
    return []

def is_text_file(file_path):
    """
    Checks if a file is a text file based on its MIME type.
    """
    mime, _ = mimetypes.guess_type(file_path)
    return mime is not None and mime.startswith('text')

def scan_directory(current_dir, base_dir, parent_ignore_lines):
    """
    Recursively scans the directory using combined .gitignore rules.
    
    Process:
      1. If current_dir contains a .gitignore file, load its rules and combine with parent_ignore_lines.
      2. Create a PathSpec object from the combined rules.
      3. For each entry in current_dir:
           - Skip the .gitignore file itself.
           - Compute the relative path (using '/' as separator).
           - If the folder/file matches the ignore rules, skip it completely (for a folder, do not scan its contents).
           - If the entry is a folder, scan recursively.
           - If the entry is a text file, add it to the result list.
    """
    result_files = []
    
    local_ignore = load_gitignore_lines(current_dir)
    combined_ignore_lines = parent_ignore_lines + local_ignore
    spec = pathspec.PathSpec.from_lines('gitwildmatch', combined_ignore_lines) if combined_ignore_lines else None

    if DEBUG:
        print(f"[DEBUG] Scanning folder: {current_dir}")
    
    try:
        with os.scandir(current_dir) as it:
            for entry in it:
                if entry.name == '.gitignore':
                    continue  # Skip the .gitignore file itself

                # Compute relative path (using '/' to match gitwildmatch rules)
                rel_path = os.path.relpath(entry.path, base_dir).replace(os.sep, '/')
                
                if entry.is_dir():
                    rel_entry = rel_path + '/'
                    if spec and spec.match_file(rel_entry):
                        if DEBUG:
                            print(f"[DEBUG] Skipping folder (ignore rule): {rel_entry}")
                        continue
                    if entry.name == 'debug':
                        if DEBUG:
                            print(f"[DEBUG] Skipping output folder: {entry.name}")
                        continue
                    if DEBUG:
                        print(f"[DEBUG] Entering folder: {rel_entry}")
                    result_files.extend(scan_directory(entry.path, base_dir, combined_ignore_lines))
                else:
                    if spec and spec.match_file(rel_path):
                        if DEBUG:
                            print(f"[DEBUG] Skipping file (ignore rule): {rel_path}")
                        continue
                    if entry.name in ['debug.py', 'combined.py', 'combined.md']:
                        if DEBUG:
                            print(f"[DEBUG] Skipping special file: {entry.name}")
                        continue
                    if is_text_file(entry.path):
                        if DEBUG:
                            print(f"[DEBUG] Adding file: {rel_path}")
                        result_files.append(entry.path)
    except PermissionError:
        if DEBUG:
            print(f"[DEBUG] PermissionError in folder: {current_dir}; skipping.")
        pass

    return result_files

def build_tree(file_paths, base_dir):
    """
    Builds a nested dictionary representing the folder structure based on the relative paths of files.
    """
    tree = {}
    for path in file_paths:
        rel = os.path.relpath(path, base_dir)
        parts = rel.split(os.sep)
        current = tree
        for part in parts:
            if part not in current:
                current[part] = {}
            current = current[part]
    return tree

def tree_to_string(tree, indent=''):
    """
    Converts the folder structure (nested dictionary) into a Markdown formatted string.
    """
    result = ''
    for key in sorted(tree.keys()):
        if tree[key]:
            result += f"{indent}- **{key}/**\n"
            result += tree_to_string(tree[key], indent + "    ")
        else:
            result += f"{indent}- {key}\n"
    return result

def get_language_from_extension(filename):
    """
    Returns the language identifier for Markdown code block based on the file extension.
    """
    ext = os.path.splitext(filename)[1].lower()
    mapping = {
        '.py': 'python',
        '.js': 'javascript',
        '.css': 'css',
        '.html': 'html',
        '.md': 'markdown',
        '.java': 'java',
        '.c': 'c',
        '.cpp': 'cpp',
        '.txt': '',  # No highlighting
    }
    return mapping.get(ext, '')

def combine_files(file_list, output_file, base_dir):
    """
    Combines all text files into a single Markdown file.
    
    The output structure includes:
      - A header and project context explanation so that both LLM and humans understand the wrapper's purpose.
      - A folder structure overview and file list.
      - For each file:
            * A "Program Start" marker with the file name and its relative path.
            * The file content in a code block (with language hint if available).
            * A "Program End" marker with the file name and its relative path.
    """
    if DEBUG:
        print(f"[DEBUG] Combining {len(file_list)} files into: {output_file}")
    with open(output_file, 'w', encoding='utf-8') as outfile:
        # Project context prompt for LLM and explanation
        outfile.write("# Combined Project Files\n\n")
        outfile.write("**Purpose:** This file is the result of combining all text files from the project. "
                      "This wrapper is designed so that an LLM can easily understand the project's context, structure, and content. "
                      "Below you will find the folder structure, file list, and content of each file.\n\n")
        
        # Folder structure overview
        outfile.write("## Project Folder Structure\n\n")
        tree = build_tree(file_list, base_dir)
        tree_str = tree_to_string(tree)
        outfile.write(tree_str)
        outfile.write("\n")
        
        # File list
        outfile.write("## File List\n\n")
        for file in file_list:
            rel_path = os.path.relpath(file, base_dir)
            outfile.write(f"- {rel_path}\n")
        outfile.write("\n")
        
        # Content of each file with "Program Start" and "Program End" markers
        outfile.write("## File Contents\n\n")
        for file in file_list:
            rel_path = os.path.relpath(file, base_dir)
            language = get_language_from_extension(file)
            # "Program Start" marker
            outfile.write(f"### Program Start: {rel_path}\n")
            outfile.write(f"**Location:** {file}\n\n")
            outfile.write("```" + language + "\n")
            try:
                with open(file, 'r', encoding='utf-8') as infile:
                    outfile.write(infile.read())
            except Exception as e:
                outfile.write(f"Error reading file: {e}")
            outfile.write("\n```\n\n")
            # "Program End" marker
            outfile.write(f"### Program End: {rel_path}\n")
            outfile.write(f"**Location:** {file}\n\n")
            if DEBUG:
                print(f"[DEBUG] Processed file: {rel_path}")

def main():
    base_dir = os.getcwd()
    start_time = time.time()
    print("[INFO] Starting directory scan...")
    file_list = scan_directory(base_dir, base_dir, [])
    end_time = time.time()
    print(f"[INFO] Directory scan complete. Found {len(file_list)} text files in {end_time - start_time:.2f} seconds.")
    
    if not file_list:
        print("[INFO] No text files found to combine.")
        return
    
    # Create output folder 'debug' if it doesn't exist
    output_dir = os.path.join(base_dir, 'debug')
    os.makedirs(output_dir, exist_ok=True)
    output_file = os.path.join(output_dir, 'combined.md')
    
    combine_files(file_list, output_file, base_dir)
    print(f"[INFO] Combined file created at: {output_file}")

if __name__ == '__main__':
    main()
