SET NAMES utf8mb4;
CREATE DATABASE IF NOT EXISTS exam_db DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE exam_db;

CREATE TABLE admins (
  id INT AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(50) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO admins (username, password_hash) VALUES 
('admin', '$2b$12$EixZaYVK1fsbw1ZfbX3OXePaWxn96p36WQoeg6H2G8G4Kz3qZ.5.a');

CREATE TABLE profiles (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(50) NOT NULL,
  age VARCHAR(10) NOT NULL,
  phone VARCHAR(20) NOT NULL,
  email VARCHAR(100) NOT NULL UNIQUE,
  advantage TEXT NOT NULL,
  skills TEXT NOT NULL,
  experience TEXT,
  education TEXT NOT NULL,
  advantage_img VARCHAR(255),
  skills_img VARCHAR(255),
  experience_img VARCHAR(255),
  education_img VARCHAR(255),
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO profiles (name, age, phone, email, advantage, skills, experience, education, advantage_img, skills_img, experience_img, education_img) VALUES 
('程锦航', '22岁', '13800000000', 'you@example.com', '个人优势内容...', '专业技能内容...', '实习经历内容...', '教育经历内容...', '', '', '', ''),
('张三', '23岁', '13800000000', 'zhangsan@test.com', '测试优势...', '测试技能...', '测试实习...', '测试教育...', '', '', '', '');

CREATE TABLE projects (
  id INT AUTO_INCREMENT PRIMARY KEY,
  profile_id INT NOT NULL,
  title VARCHAR(100) NOT NULL,
  tech_stack VARCHAR(100),
  description TEXT NOT NULL,
  image_url VARCHAR(255),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_profile_id (profile_id),
  CONSTRAINT fk_profile FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO projects (profile_id, title, tech_stack, description, image_url) VALUES 
(1, '租房后台管理系统', 'Vue3 + Spring Boot', '负责前端页面渲染与组件化开发，封装公共组件。', ''),
(1, '个人动态简历网站', 'Flask + MySQL + Redis', '全栈开发，实现动态配置与安全鉴权。', ''),
(1, '基于K8s的微服务部署', 'K8s + Docker', '将项目容器化并编写Yaml清单实现高可用。', ''),
(2, '测试项目A', 'React', '测试项目A的描述', ''),
(2, '测试项目B', 'Node.js', '测试项目B的描述', '');
