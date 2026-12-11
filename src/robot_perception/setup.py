from glob import glob

from setuptools import find_packages, setup

package_name = 'robot_perception'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml', 'requirements.txt']),
        ('share/' + package_name + '/launch', glob('launch/*.launch.py')),
        ('share/' + package_name + '/config', glob('config/*.yaml')),
        ('share/' + package_name + '/models', glob('models/*')),
    ],
    install_requires=[
        'setuptools',
        'numpy<2.0',
        'onnxruntime>=1.15,<2',
        'motpy==0.0.10',
    ],
    zip_safe=False,
    maintainer='Amen Ellah Kerimi',
    maintainer_email='amenellah.kerimi@fsb.ucar.tn',
    description='USB camera ONNX person detection, tracking, and target estimation.',
    license='MIT',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'camera = robot_perception.camera_node:main',
            'perception = robot_perception.perception_node:main',
        ],
    },
)
