import os

os.environ["OPENCV_IO_ENABLE_OPENEXR"] = "1"
import cv2
import numpy as np
import re


def pfm2np(pfm_file_path):
    with open(pfm_file_path, 'rb') as pfm_file:
        header = pfm_file.readline().decode("utf-8").strip()
        channel = 3 if header == 'PF' else 1

        dim_match = re.match(r'^(\d+)\s(\d+)\s$', pfm_file.readline().decode('utf-8'))
        if dim_match:
            width, height = map(int, dim_match.groups())
        else:
            raise Exception("Malformed PFM header.")

        scale = float(pfm_file.readline().decode().strip())
        if scale < 0:
            endian = '<'  # little endlian
            scale = -scale
        else:
            endian = '>'  # big endlian

        disparity = np.fromfile(pfm_file, endian + 'f')

        img = np.reshape(disparity, newshape=(height, width, channel))
        img = np.flipud(img)
        return img


def main():
    dataroot = 'D:\\json\\'
    sceneList = os.listdir(dataroot)
    for scene in sceneList:
        imgList = os.listdir(dataroot + scene)
        for img in imgList:
            if img.endswith("pfm"):
                imgName = os.path.splitext(img)[0]
                if imgName.endswith('A') or imgName.endswith('B') or imgName.endswith(
                        'Variance') or 'Tungsten' in imgName:
                    continue
                np_img = pfm2np(dataroot + scene + "\\" + img)
                # print(np_img[0][0])
                # cv2.imshow(img, np_img)
                # cv2.waitKey(1000)
                exr_img = cv2.cvtColor(np_img, cv2.COLOR_BGR2RGB)
                # cv2.imshow(img, exr_img)
                # cv2.waitKey(1000)
                print(img)
                cv2.imwrite(dataroot + scene + "\\" + imgName + ".exr", exr_img)


if __name__ == '__main__':
    main()
