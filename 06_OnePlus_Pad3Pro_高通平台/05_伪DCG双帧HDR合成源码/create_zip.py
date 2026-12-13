import os, zipfile

source_dir = r'<PROJECT_ROOT>\magisk_module'
output_zip = r'<PROJECT_ROOT>\OnePlus_Pad_3_Pro_Simulated_DCG_RAW_HAL_v2.0.zip'

with zipfile.ZipFile(output_zip, 'w', zipfile.ZIP_DEFLATED) as zipf:
    for root, dirs, files in os.walk(source_dir):
        for file in files:
            full_path = os.path.join(root, file)
            # Compute relative path and normalize with forward slashes
            rel_path = os.path.relpath(full_path, source_dir)
            arcname = rel_path.replace('\\', '/')
            zipf.write(full_path, arcname)
            print(f"Added: {arcname}")

print(f"Zip created successfully: {output_zip} ({os.path.getsize(output_zip)} bytes)")
