import os
import zipfile

def create_zip_archive(output_filename="Good Price.zip", source_dir="."):
    # Files and directories to completely ignore
    exclude_dirs = {'.git', '.devin', 'venv', '__pycache__', 'htmlcov'}
    exclude_files = {'tailwindcss'}
    exclude_extensions = ('.zip', '.db', '.sqlite3','.env')

    print(f"Creating archive: {output_filename}...")
    count = 0

    with zipfile.ZipFile(output_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for dirpath, dirnames, filenames in os.walk(source_dir):
            # Modifying dirnames in-place lets os.walk skip excluded directories entirely
            dirnames[:] = [d for d in dirnames if d not in exclude_dirs]

            for filename in filenames:
                # Skip excluded specific files or file extensions
                if filename in exclude_files or filename.endswith(exclude_extensions):
                    continue

                full_path = os.path.join(dirpath, filename)
                # Avoid archiving the output file itself if it's in the same directory
                if os.path.abspath(full_path) == os.path.abspath(output_filename):
                    continue

                # Calculate the path relative to the source directory for clean structure inside the zip
                arcname = os.path.relpath(full_path, source_dir)
                zipf.write(full_path, arcname)
                count += 1

    print(f"Successfully zipped {count} files into '{output_filename}'.")

if __name__ == "__main__":
    create_zip_archive()
