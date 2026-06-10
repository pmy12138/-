import os
import shutil

root_path = '../JSON'
L_path = '../datasets/L'
normal_path = '../datasets/normal'
depth_path = '../datasets/depth'
albedo_path = '../datasets/albedo'

for file_name in os.listdir(root_path):
    file_path = os.path.join(root_path, file_name)

    # 检查是否是目录
    if os.path.isdir(file_path):
        for item in os.listdir(file_path):
            if item.endswith('.png'):
                source = os.path.join(file_path, item)
                if 'normal' in item:
                    destination = os.path.join(normal_path, item)
                elif 'depth' in item:
                    destination = os.path.join(depth_path, item)
                elif 'albedo' in item:
                    destination = os.path.join(albedo_path, item)
                # elif 'color' in item:
                #     os.remove(source)
                else:
                    destination = os.path.join(L_path, item)
                # 移动文件
                shutil.move(source, destination)
                print(f"Moved {source} to {destination}")


