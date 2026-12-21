package com.zhongyue.interview.repository;

import com.zhongyue.interview.data.Resume;
import org.springframework.data.jpa.repository.JpaRepository;

public interface  ResumeRepository extends JpaRepository<Resume, Long> {
    Resume findByName(String name);

}
