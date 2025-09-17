import os

def fix_encoding_in_directory(directory):
    """
    Fixes the encoding of all CSV files in a directory.
    It reads them with GB18030 and writes them back with UTF-8.
    """
    print(f"开始处理目录: {directory}")
    # 尝试多种编码进行解码
    encodings_to_try = ['utf-8', 'gb18030', 'gbk', 'latin-1']
    
    for filename in os.listdir(directory):
        if filename.endswith(".csv"):
            file_path = os.path.join(directory, filename)
            content = None
            for encoding in encodings_to_try:
                try:
                    with open(file_path, 'r', encoding=encoding) as f:
                        content = f.read()
                    print(f"文件 {filename} 成功使用 {encoding} 解码。")
                    break  # 成功解码，跳出编码循环
                except UnicodeDecodeError:
                    continue  # 当前编码失败，尝试下一个
                except Exception as e:
                    print(f"处理文件 {filename} 时发生错误: {e}")
                    content = None # Ensure content is reset on other errors
                    break # Break out of the encoding loop if another error occurs

            if content is not None:
                try:
                    with open(file_path, 'w', encoding='utf-8') as f:
                        f.write(content)
                    print(f"成功将文件 {filename} 转换为 UTF-8 编码并保存。")
                except Exception as e:
                    print(f"写入文件 {filename} 时发生错误: {e}")
            else:
                print(f"警告：文件 {filename} 无法使用任何尝试的编码解码。")
    print("处理完成。")

if __name__ == "__main__":
    base_directory = "../data/raw/original_data/"
    sub_directories = ["BJ", "SH", "SZ"]

    for sub_dir in sub_directories:
        target_directory = os.path.join(base_directory, sub_dir)
        fix_encoding_in_directory(target_directory)
