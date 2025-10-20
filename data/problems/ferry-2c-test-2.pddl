;;; Ferry problem

;;; Ferry problem with two cars and two ports

(define (problem ferry_0)
(:domain ferry)

(:objects c0 c1 - car
          p0 p1 - port)

(:init  
    (at c0 p0)
    (in c1)
    (at-ferry p1)
)

;;; When generating traces we don't care about the goal
(:goal
    (and)
)
)