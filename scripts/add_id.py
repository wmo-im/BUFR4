#!/usr/bin/env python3
"""
Script to add an 'ID' column to BUFRCREX CSV files for any language folder.

For TableB files:
  - Format: bufr4/{F}/{XX}/{YYY}
  - Example: FXY=000001 -> ID=bufr4/0/00/001

For CodeFlag files:
  - Format: bufr4/{F}/{XX}/{YYY}/{CodeFigure}
  - Example: FXY=001003, CodeFigure=1 -> ID=bufr4/0/01/003/1
  - Note: If CodeFigure contains multiple words (e.g., "All 6"), they are joined with hyphens ("All-6")

For TableD files:
  - Format: bufr4/{F}/{XX}/{YYY}/{position}/{FXY2}
  - Example: FXY1=301001, position=1, FXY2=001001 -> ID=bufr4/3/01/001/1/001001
  - Position is the row number within each unique FXY1 group

For TableC files:
  - Format: bufr4/{FXY}
  - Example: FXY=201YYY -> ID=bufr4/201YYY

For TableA files:
  - Format: bufr4/a/{CodeFigure}
  - Example: CodeFigure=1 -> ID=bufr4/a/1

Usage:
  python add_id_column_bufr4_fixed.py --lang=fr           # Process French files, skip existing ID columns
  python add_id_column_bufr4_fixed.py --lang=es           # Process Spanish files, skip existing ID columns
  python add_id_column_bufr4_fixed.py --lang=fr --replace # Process French files, replace existing ID columns
  python add_id_column_bufr4_fixed.py --lang=all          # Process all language folders
  python add_id_column_bufr4_fixed.py --lang=es --force-all # Force processing of all files, even with errors
"""

import csv
import glob
import argparse
from pathlib import Path
import os


def clean_string(value):
    """Remove BOM character and clean a string value."""
    if value and isinstance(value, str):
        # Remove BOM character
        if value.startswith('\ufeff'):
            value = value.replace('\ufeff', '')
    return value


def parse_fxy_to_path(fxy_value):
    """
    Parse FXY value and convert to path format F/XX/YYY.
    Handles both standard FXY format (e.g., '301150') and formats with spaces (e.g., '301 150')
    """
    if not fxy_value or not isinstance(fxy_value, str):
        return ""
    
    # Remove any spaces in the FXY value
    fxy_clean = fxy_value.replace(' ', '')
    
    # Check if the cleaned value is the right length
    if len(fxy_clean) != 6:
        return ""
    
    try:
        # Extract F (1 digit), XX (2 digits), YYY (3 digits)
        f = fxy_clean[0]
        xx = fxy_clean[1:3]
        yyy = fxy_clean[3:6]
        
        return f"{f}/{xx}/{yyy}"
    except Exception:
        return ""


def clean_code_figure(code_figure):
    """
    Clean CodeFigure value and handle special cases like 'Los X'.
    """
    if not code_figure:
        return ""
    
    if isinstance(code_figure, str):
        code_figure = code_figure.strip()
        
        # Handle Spanish 'Los X' format
        if code_figure.startswith('Los '):
            parts = code_figure.split()
            if len(parts) > 1:
                return parts[1]
        
        # For other cases with multiple words, join with hyphens
        parts = code_figure.split()
        if len(parts) > 1:
            return '-'.join(parts)
    
    return str(code_figure)


def parse_fxy_to_id(fxy_value, code_figure=None):
    """
    Generate ID value based on FXY and optional CodeFigure.
    """
    # Clean inputs
    fxy_value = clean_string(fxy_value)
    
    # Check for valid FXY
    if not fxy_value or len(fxy_value) != 6:
        return ""
    
    # Get path format
    path = parse_fxy_to_path(fxy_value)
    if not path:
        return ""
    
    # Base ID
    base_id = f"bufr4/{path}"
    
    # Add code figure if provided
    if code_figure:
        cleaned_code = clean_code_figure(code_figure)
        if cleaned_code:
            return f"{base_id}/{cleaned_code}"
    
    return base_id


def add_id_column_to_csv(file_path, file_type='tableb', replace_existing=False, force_all=False):
    """
    Add 'ID' column to a CSV file.
    """
    print(f"Processing: {file_path}")
    
    # Check if file exists
    if not os.path.exists(file_path):
        print(f"  ERROR: File does not exist: {file_path}")
        return False
    
    # Read file content
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception as e:
        print(f"  ERROR reading file: {e}")
        return False
    
    # Check if file has content
    if not content.strip():
        print(f"  WARNING: Empty file: {file_path}")
        return False
    
    is_spanish_file = 'spanish' in str(file_path)
    
    # Read the original CSV data directly using csv.reader for better handling of data rows
    orig_rows = []
    with open(file_path, 'r', encoding='utf-8', newline='') as f:
        reader = csv.reader(f)
        orig_rows = list(reader)
    
    if not orig_rows:
        print(f"  WARNING: No data found in file: {file_path}")
        return False
        
    # Get header row and all data rows
    header_row = orig_rows[0]
    data_rows = orig_rows[1:]
    
    # Clean fieldnames from BOM characters and surrounding whitespace
    fieldnames = [clean_string(name).strip() for name in header_row]

    # Check for an existing ID column by exact (case-insensitive) column name,
    # so columns like 'noteIDs' are not mistaken for it
    id_index = next((i for i, name in enumerate(fieldnames) if name.lower() == 'id'), None)
    has_id_column = id_index is not None

    if has_id_column and not replace_existing:
        print(f"  \u23ed\ufe0f  ID column already exists, skipping (use --replace to regenerate)...")
        return False
    elif has_id_column:
        print(f"  🔄 Replacing existing ID column...")
        # Normalise a legacy 'Id' header to 'ID'
        fieldnames[id_index] = 'ID'

    # Convert to list of dictionaries for processing
    rows = []
    for row_data in data_rows:
        if not row_data or not any(row_data):
            continue  # Skip empty rows
            
        row = {}
        for i, field in enumerate(fieldnames):
            if i < len(row_data):
                row[field] = row_data[i]
            else:
                row[field] = ''
        rows.append(row)
    
    # Skip validation if force_all is enabled
    if not force_all:
        # Basic validation based on file type
        fxy_found = any('FXY' in f for f in fieldnames)
        if file_type == 'tableb' and not fxy_found:
            print(f"  WARNING: No FXY column found in {file_path}")
            return False
        elif file_type == 'codeflag':
            if not fxy_found:
                print(f"  WARNING: No FXY column found in {file_path}")
                return False
            code_figure_found = any('CodeFigure' in f for f in fieldnames)
            if not is_spanish_file and not code_figure_found:
                print(f"  WARNING: No CodeFigure column found in {file_path}")
                return False
    else:
        print(f"  🛠️ FORCE MODE: Bypassing validation checks for {file_path}")
    
    # Generate ID column for each row
    processed_rows = []
    
    if file_type == 'tabled':
        # For TableD files, track position within FXY1 groups
        fxy1_positions = {}  # Track position for each FXY1 value
        
        for row in rows:
            # Find FXY1 and FXY2 values
            fxy1_value = None
            fxy2_value = None
            
            # First look for exact FXY1 and FXY2 fields
            for field in fieldnames:
                if field and 'FXY1' in field and field in row:
                    fxy1_value = row[field]
                if field and 'FXY2' in field and field in row:
                    fxy2_value = row[field]
            
            # If not found, check for standard naming in Spanish files (FXY as FXY1)
            if not fxy1_value:
                for field in fieldnames:
                    if field and field == 'FXY' and field in row and row[field]:
                        fxy1_value = row[field]
                        break
            
            # If still not found, try generic column detection
            if not fxy1_value:
                fxy_candidates = []
                for field in fieldnames:
                    if field in row and row[field] and isinstance(row[field], str):
                        # Look for something that could be an FXY value (with or without spaces)
                        val = row[field].replace(' ', '')
                        if len(val) == 6 and val.isdigit():
                            fxy_candidates.append(row[field])
                
                if fxy_candidates:
                    fxy1_value = fxy_candidates[0]  # Use first candidate
            
            # If still no FXY2, look for any column that might contain it
            if not fxy2_value:
                for field in fieldnames:
                    if field and field not in ['FXY', 'FXY1'] and field in row and row[field]:
                        # Check if value looks like it could be an FXY value
                        val = str(row[field])
                        if val.replace(' ', '').isdigit():
                            fxy2_value = val
                            break
            
            # Generate ID
            if fxy1_value:
                # Clean FXY1 value (remove spaces)
                fxy1_clean = fxy1_value.replace(' ', '')
                
                # Increment position for this FXY1 group
                if fxy1_clean not in fxy1_positions:
                    fxy1_positions[fxy1_clean] = 0
                fxy1_positions[fxy1_clean] += 1
                position = fxy1_positions[fxy1_clean]
                
                # Parse FXY1, keep FXY2 as-is
                fxy1_path = parse_fxy_to_path(fxy1_value)
                
                if fxy1_path and fxy2_value:
                    row['ID'] = f"bufr4/{fxy1_path}/{position}/{fxy2_value}"
                elif fxy1_path:
                    # Use a default value for FXY2 if missing
                    row['ID'] = f"bufr4/{fxy1_path}/{position}/000000"
                else:
                    row['ID'] = ""
            else:
                row['ID'] = ""
                
            processed_rows.append(row)
            
    elif file_type == 'tablec':
        # Process TableC files - simple format: bufr4/{FXY}
        for row in rows:
            # Find FXY value
            fxy_value = None
            for field in fieldnames:
                if field and 'FXY' in field and field in row:
                    fxy_value = row[field]
                    break
                    
            if fxy_value:
                row['ID'] = f"bufr4/{fxy_value}"
            else:
                row['ID'] = ""
                
            processed_rows.append(row)
            
    elif file_type == 'tablea':
        # Process TableA files - format: bufr4/a/{CodeFigure}
        for row in rows:
            code_figure = None
            
            # Look specifically for CodeFigure field first
            for field in fieldnames:
                if field and 'CodeFigure' in field and field in row and row[field]:
                    code_figure = row[field]
                    break
            
            # If not found, try other possible columns
            if not code_figure:
                for code_field in ['Code', 'TableACode', 'Number', 'FXY']:
                    for field in fieldnames:
                        if field and code_field.lower() in field.lower() and field in row and row[field]:
                            code_figure = row[field]
                            break
                    if code_figure:
                        break
            
            # Use row index if needed
            if not code_figure and force_all:
                code_figure = str(rows.index(row) + 1)
                print(f"  WARNING: No CodeFigure found for Table A row, using index: {code_figure}")
            
            if code_figure:
                row['ID'] = f"bufr4/a/{code_figure}"
            else:
                row['ID'] = ""
            
            processed_rows.append(row)
    else:
        # Process TableB and CodeFlag files
        for row in rows:
            # Find FXY value
            fxy_value = None
            for field in fieldnames:
                if field and 'FXY' in field and field in row:
                    fxy_value = row[field]
                    break
            
            # For CodeFlag files, also find CodeFigure
            code_figure = None
            if file_type == 'codeflag':
                for field in fieldnames:
                    if field and 'CodeFigure' in field and field in row:
                        code_figure = row[field]
                        break
                        
                # Handle Spanish 'Los X' format
                if isinstance(code_figure, str) and code_figure.startswith('Los '):
                    code_figure = code_figure.replace('Los ', '')
            
            # Generate ID
            if fxy_value:
                if file_type == 'codeflag' and code_figure:
                    row['ID'] = parse_fxy_to_id(fxy_value, code_figure)
                else:
                    row['ID'] = parse_fxy_to_id(fxy_value)
            else:
                row['ID'] = ""
                
            processed_rows.append(row)
    
    # Write processed rows back to file
    try:
        # Define new fieldnames ensuring we add ID at the front but preserve all other columns
        if has_id_column:
            # When replacing, keep the existing order of columns
            new_fieldnames = fieldnames
        else:
            # When adding ID, make it the first column
            new_fieldnames = ['ID'] + [f for f in fieldnames if f.lower() != 'id']
        
        # Write to file using csv.DictWriter with lineterminator='\n' to ensure proper line endings
        with open(file_path, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=new_fieldnames, restval='', lineterminator='\n')
            writer.writeheader()
            writer.writerows(processed_rows)
        
        action = 'Replaced' if has_id_column else 'Added'
        print(f"  ✓ {action} ID column with {len(processed_rows)} rows")
        return True
    except Exception as e:
        print(f"  ERROR writing file: {e}")
        return False


def main():
    """Main function to process BUFRCREX CSV files for specified language."""
    
    # Parse command line arguments
    parser = argparse.ArgumentParser(
        description='Add ID column to BUFRCREX CSV files for any language folder',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python add_id_column_bufr4_fixed.py --lang=fr           # Process French files, skip existing ID columns
  python add_id_column_bufr4_fixed.py --lang=es           # Process Spanish files, skip existing ID columns
  python add_id_column_bufr4_fixed.py --lang=fr --replace # Process French files, replace existing ID columns
  python add_id_column_bufr4_fixed.py --lang=all          # Process all language folders
  python add_id_column_bufr4_fixed.py --lang=es --force-all # Force processing of all files, even with errors
        """
    )
    parser.add_argument(
        '--replace', '--force',
        action='store_true',
        dest='replace_existing',
        help='Replace existing ID columns (default: skip files with existing ID)'
    )
    parser.add_argument(
        '--force-all',
        action='store_true',
        dest='force_all',
        help='Force ID generation for all files, bypassing validation checks'
    )
    parser.add_argument(
        '--lang',
        type=str,
        required=True,
        choices=['fr', 'es', 'en', 'all'],
        help='Language folder to process (fr=French, es=Spanish, en=English, all=All languages)'
    )
    args = parser.parse_args()
    
    # Find all matching files in the BUFR4 directory
    # The CSV files live in the repository root (the parent of scripts/)
    bufr4_dir = Path(__file__).resolve().parent.parent
    
    if not bufr4_dir.exists():
        print(f"ERROR: Directory not found: {bufr4_dir}")
        return

    # Define language folders to process
    lang_dirs = []
    if args.lang == 'all':
        # Process all language folders
        lang_dirs = ['en', 'french', 'spanish']
    else:
        # Map language code to directory name
        lang_map = {
            'fr': 'french',
            'es': 'spanish',
            'en': 'en'
        }
        lang_dirs = [lang_map[args.lang]]
    
    # Show mode
    if args.replace_existing:
        print(f"🔄 MODE: Replace existing ID columns")
    else:
        print(f"⏭️  MODE: Skip files with existing ID columns (use --replace to regenerate)")
    
    if args.force_all:
        print(f"🛠️ FORCE MODE: Bypassing validation checks for all files\n")
    else:
        print("")
    
    # Process each language directory
    for lang_dir in lang_dirs:
        print(f"\n==== Processing {lang_dir.upper()} files ====\n")
        
        lang_path = bufr4_dir
        if lang_dir != 'en':
            lang_path = bufr4_dir / lang_dir
            if not lang_path.exists():
                print(f"ERROR: Language directory not found: {lang_path}")
                continue
        
        # File patterns based on language
        prefix = "" if lang_dir == 'en' else " " if lang_dir == 'french' else ""
        suffix = "_en" if lang_dir == 'en' else "_fr" if lang_dir == 'french' else "_es" if lang_dir == 'spanish' else f"_{lang_dir[:2]}"
        
        # Process TableB files
        tableb_pattern = str(lang_path / f"{prefix}BUFRCREX_TableB{suffix}_*.csv")
        tableb_files = sorted(glob.glob(tableb_pattern))
        
        # Process CodeFlag files
        codeflag_pattern = str(lang_path / f"BUFRCREX_CodeFlag{suffix}_*.csv")
        codeflag_files = sorted(glob.glob(codeflag_pattern))
        
        # Process TableD files (BUFR only, exclude CREX)
        tabled_pattern = str(lang_path / f"BUFR_TableD{suffix}_*.csv")
        tabled_files = sorted(glob.glob(tabled_pattern))
        
        # Process TableC files
        tablec_pattern = str(lang_path / f"BUFR_TableC{suffix}.csv")
        tablec_files = sorted(glob.glob(tablec_pattern))
        
        # Process TableA files
        tablea_pattern = str(lang_path / f"BUFR_TableA{suffix}.csv")
        tablea_files = sorted(glob.glob(tablea_pattern))
        
        total_files = len(tableb_files) + len(codeflag_files) + len(tabled_files) + len(tablec_files) + len(tablea_files)
        
        if total_files == 0:
            print(f"No files found for {lang_dir}")
            continue
        
        print(f"Found {len(tableb_files)} TableB, {len(codeflag_files)} CodeFlag, {len(tabled_files)} TableD, {len(tablec_files)} TableC, and {len(tablea_files)} TableA files to process\n")
        
        # Track statistics for this language
        stats = {'processed': 0, 'skipped': 0, 'errors': 0}
        
        # Process TableB files
        if tableb_files:
            print("=== Processing TableB files ===")
            for file_path in tableb_files:
                try:
                    result = add_id_column_to_csv(file_path, file_type='tableb', replace_existing=args.replace_existing, force_all=args.force_all)
                    if result:
                        stats['processed'] += 1
                    else:
                        stats['skipped'] += 1
                except Exception as e:
                    print(f"  ERROR processing {file_path}: {e}")
                    stats['errors'] += 1
        
        # Process CodeFlag files
        if codeflag_files:
            print("\n=== Processing CodeFlag files ===")
            for file_path in codeflag_files:
                try:
                    result = add_id_column_to_csv(file_path, file_type='codeflag', replace_existing=args.replace_existing, force_all=args.force_all)
                    if result:
                        stats['processed'] += 1
                    else:
                        stats['skipped'] += 1
                except Exception as e:
                    print(f"  ERROR processing {file_path}: {e}")
                    stats['errors'] += 1
        
        # Process TableD files
        if tabled_files:
            print("\n=== Processing TableD files ===")
            for file_path in tabled_files:
                try:
                    result = add_id_column_to_csv(file_path, file_type='tabled', replace_existing=args.replace_existing, force_all=args.force_all)
                    if result:
                        stats['processed'] += 1
                    else:
                        stats['skipped'] += 1
                except Exception as e:
                    print(f"  ERROR processing {file_path}: {e}")
                    stats['errors'] += 1
        
        # Process TableC files
        if tablec_files:
            print("\n=== Processing TableC files ===")
            for file_path in tablec_files:
                try:
                    result = add_id_column_to_csv(file_path, file_type='tablec', replace_existing=args.replace_existing, force_all=args.force_all)
                    if result:
                        stats['processed'] += 1
                    else:
                        stats['skipped'] += 1
                except Exception as e:
                    print(f"  ERROR processing {file_path}: {e}")
                    stats['errors'] += 1
                    
        # Process TableA files
        if tablea_files:
            print("\n=== Processing TableA files ===")
            for file_path in tablea_files:
                try:
                    result = add_id_column_to_csv(file_path, file_type='tablea', replace_existing=args.replace_existing, force_all=args.force_all)
                    if result:
                        stats['processed'] += 1
                    else:
                        stats['skipped'] += 1
                except Exception as e:
                    print(f"  ERROR processing {file_path}: {e}")
                    stats['errors'] += 1
        
        # Print summary for this language
        print(f"\n{'='*60}")
        print(f"✓ {lang_dir.upper()} processing complete!")
        print(f"{'='*60}")
        print(f"  📊 Total files found: {total_files}")
        print(f"  ✅ Processed: {stats['processed']}")
        if stats['skipped'] > 0:
            print(f"  ⏭️  Skipped: {stats['skipped']}")
        if stats['errors'] > 0:
            print(f"  ❌ Errors: {stats['errors']}")
        print(f"{'='*60}")


if __name__ == "__main__":
    main()
