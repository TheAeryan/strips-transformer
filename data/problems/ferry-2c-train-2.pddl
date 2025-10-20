;;; Ferry problem

;;; Ferry problem with two cars and two ports

(define (problem ferry_0)
(:domain ferry)

(:objects c0 c1 - car
          p0 p1 - port)

(:init  
    (empty)
    (at c0 p0)
    (at c1 p1)
    (at-ferry p0)
)

;;; When generating traces we don't care about the goal
(:goal
    (and)
)
)